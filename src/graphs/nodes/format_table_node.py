from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.runtime import Runtime

from coze_coding_utils.runtime_ctx.context import Context
from graphs.nodes.anomaly_parsing import normalize_channels, sort_channels
from graphs.state import FormatTableInput, FormatTableOutput

EMPTY_RESULT = "未发现费用率环比波动超过20%的异常渠道。"
HEADER = [
    "| 渠道名 | 异常类型 | 波动幅度 | 归因假设 |",
    "| --- | --- | --- | --- |",
]


def _safe_cell(value: Any) -> str:
    """将单元格值转为字符串并转义 Markdown 表格竖线。"""
    if value is None:
        return ""
    return str(value).replace("|", "\\|").replace("\r", " ").replace("\n", " ").strip()


def format_table_node(
    state: FormatTableInput,
    config: RunnableConfig,
    runtime: Runtime[Context],
) -> FormatTableOutput:
    """
    title: 分析结果表格化
    desc: 将异常渠道分析结果渲染为 Markdown 表格（按波动幅度绝对值从大到小排序）
    """
    # 使用 runtime 上下文，保持请求追踪
    _ctx = runtime.context

    # 再归一化一次：无论上游给的是原始模型 payload 还是已清洗的 channels，都能安全渲染
    channels = sort_channels(normalize_channels(state.analysis_json))
    if not channels:
        return FormatTableOutput(result_table=EMPTY_RESULT)

    lines = list(HEADER)
    for channel in channels:
        lines.append(
            "| "
            + " | ".join(
                _safe_cell(channel.get(field))
                for field in (
                    "channel_name",
                    "anomaly_type",
                    "fluctuation",
                    "attribution_hypothesis",
                )
            )
            + " |"
        )

    return FormatTableOutput(result_table="\n".join(lines))
