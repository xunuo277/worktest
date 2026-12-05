import json
import os
from typing import Any

from jinja2 import Template
from langchain_core.messages import HumanMessage, SystemMessage
from langchain_core.runnables import RunnableConfig
from langgraph.runtime import Runtime

from coze_coding_utils.runtime_ctx.context import Context
from coze_coding_dev_sdk import LLMClient
from graphs.state import AnalyzeAnomalyInput, AnalyzeAnomalyOutput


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


def _parse_analysis_json(text: str) -> dict:
    """解析 LLM 返回的 JSON，兼容代码块包裹与前后缀噪音。"""
    if not text:
        return {"channels": []}
    cleaned = text.strip()
    # 提取 ```json ... ``` 块
    if cleaned.startswith("```"):
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            cleaned = cleaned[start : end + 1]
    else:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            cleaned = cleaned[start : end + 1]
    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
        return {"channels": []}
    except json.JSONDecodeError:
        return {"channels": []}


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

    cfg_file = os.path.join(os.getenv("COZE_WORKSPACE_PATH", ""), config["metadata"]["llm_cfg"])
    with open(cfg_file, "r", encoding="utf-8") as fd:
        _cfg = json.load(fd)

    llm_config = _cfg.get("config", {})
    sp = _cfg.get("sp", "")
    up = _cfg.get("up", "")

    up_tpl = Template(up)
    user_prompt = up_tpl.render({"sales_description": state.sales_description})

    client = LLMClient(ctx=ctx)
    messages = [
        SystemMessage(content=sp),
        HumanMessage(content=user_prompt),
    ]

    response = client.invoke(
        messages=messages,
        model=llm_config.get("model") or "doubao-seed-2-0-pro-260215",
        temperature=llm_config.get("temperature", 0.2),
        top_p=llm_config.get("top_p", 0.7),
        max_completion_tokens=llm_config.get("max_completion_tokens", 2000),
        thinking=llm_config.get("thinking", "enabled"),
    )

    text = _extract_text(response.content)
    analysis_json = _parse_analysis_json(text)

    return AnalyzeAnomalyOutput(analysis_json=analysis_json)