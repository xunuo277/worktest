import json
import logging
import os
from typing import Any, Dict

from jinja2 import Template
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from langgraph.runtime import Runtime

from coze_coding_utils.runtime_ctx.context import Context
from coze_coding_dev_sdk import LLMClient
from graphs.nodes.anomaly_parsing import (
    extract_json_object,
    normalize_channels,
    parse_analysis_json,
)
from graphs.state import AnalyzeAnomalyInput, AnalyzeAnomalyOutput

logger = logging.getLogger(__name__)

DEFAULT_LLM_CFG = "config/analysis_llm_cfg.json"
DEFAULT_MODEL = "doubao-seed-2-0-pro-260215"

# 模型偶尔会把 JSON 包在解释里或输出代码块，解析失败时补一句更强的约束再试一次
MAX_ATTEMPTS = 2
JSON_RETRY_HINT = (
    "上一轮输出无法解析为 JSON。请只返回一个 JSON 对象，"
    "不要输出解释、前言、Markdown 代码块标记或任何 JSON 之外的字符。"
)


def _extract_text(content: Any) -> str:
    """安全地将 LLM 响应内容转换为纯字符串。"""
    if isinstance(content, str):
        return content.strip()
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                text_val = item.get("text", "")
                if isinstance(text_val, str):
                    parts.append(text_val)
        return " ".join(parts).strip()
    return str(content).strip()


def _resolve_cfg_path(rel_path: str) -> str:
    """定位 LLM 配置文件。

    平台运行时通过 COZE_WORKSPACE_PATH 指定工作区；本地未设置时回退到仓库根目录，
    避免"必须设置环境变量才能本地跑通"。
    """
    workspace = os.getenv("COZE_WORKSPACE_PATH", "").strip()
    if workspace:
        return os.path.join(workspace, rel_path)
    repo_root = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
    return os.path.join(repo_root, rel_path)


def _load_llm_cfg(config: RunnableConfig) -> Dict[str, Any]:
    """读取节点 metadata 中声明的 LLM 配置（模型参数 / system prompt / user prompt）。"""
    metadata = (config or {}).get("metadata") or {}
    rel_path = metadata.get("llm_cfg") or DEFAULT_LLM_CFG

    cfg_path = _resolve_cfg_path(rel_path)
    if not os.path.isfile(cfg_path):
        raise FileNotFoundError(f"LLM 配置文件不存在: {cfg_path}")
    with open(cfg_path, "r", encoding="utf-8") as fd:
        return json.load(fd)


def analyze_anomaly_node(
    state: AnalyzeAnomalyInput,
    config: RunnableConfig,
    runtime: Runtime[Context],
) -> AnalyzeAnomalyOutput:
    """
    title: 渠道费用率异常分析
    desc: 解析渠道销售数据描述，找出费用率环比波动超过20%的异常渠道，并给出归因假设（待验证假设）
    integrations: 大语言模型
    """
    ctx = runtime.context

    cfg = _load_llm_cfg(config)
    llm_config = cfg.get("config", {}) or {}
    system_prompt = cfg.get("sp", "")
    user_prompt = Template(cfg.get("up", "")).render({"data_text": state.data_text})

    client = LLMClient(ctx=ctx)

    last_output = ""
    for attempt in range(1, MAX_ATTEMPTS + 1):
        # 重试时把约束拼进同一条 user 消息，避免出现连续两条 Human 消息（部分模型不接受该角色序列）
        user_content = user_prompt if attempt == 1 else f"{user_prompt}\n\n{JSON_RETRY_HINT}"
        messages: list[Any] = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=user_content),
        ]

        response = client.invoke(
            messages=messages,
            model=llm_config.get("model") or DEFAULT_MODEL,
            temperature=llm_config.get("temperature", 0.1),
            top_p=llm_config.get("top_p", 0.7),
            max_completion_tokens=llm_config.get("max_completion_tokens", 2000),
            thinking=llm_config.get("thinking", "enabled"),
        )
        last_output = _extract_text(response.content)

        if extract_json_object(last_output):
            channels = normalize_channels(parse_analysis_json(last_output))
            logger.info("analyze_anomaly: attempt=%s, channels=%s", attempt, len(channels))
            # 明确返回空列表 = "确实没有异常"，与"解析失败"区分开
            return AnalyzeAnomalyOutput(analysis_json={"channels": channels})

        logger.warning(
            "analyze_anomaly: 第 %s 次输出不是合法 JSON（前 200 字符：%s）",
            attempt,
            last_output[:200],
        )

    # 解析失败不能静默返回空结果，否则业务方会误判为"没有异常渠道"
    raise RuntimeError(
        f"模型返回结果无法解析为 JSON，已重试 {MAX_ATTEMPTS} 次。原始输出片段: {last_output[:300]!r}"
    )
