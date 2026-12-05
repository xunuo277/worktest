from typing import Any

from langchain_core.runnables import RunnableConfig
from langgraph.runtime import Runtime

from coze_coding_utils.runtime_ctx.context import Context
from graphs.state import FormatTableInput, FormatTableOutput


def _safe_cell(value: Any) -> str:
    """将单元格值转为字符串并转义 Markdown 表格竖线。"""
    if value is None:
        return ""
    return str(value).replace("|", "\\|").replace("\n", " ")


def format_table_node(
    state: FormatTableInput,
    config: RunnableConfig,
    runtime: Runtime[Context],
) -> FormatTableOutput:
    """
    title: 分析结果表格化
    desc: 将异常渠道分析结果渲染为 Markdown 表格
    """
    # 使用 runtime 上下文，保持请求追踪
    _ctx = runtime.context

    analysis = state.analysis_json
    if not isinstance(analysis, dict):
        return FormatTableOutput(result_table="未发现费用率环比波动超过20%的异常渠道。")

    channels = analysis.get("channels", [])
    if not isinstance(channels, list) or len(channels) == 0:
        return FormatTableOutput(result_table="未发现费用率环比波动超过20%的异常渠道。")

    lines: list[str] = [
        "| 渠道名 | 异常类型 | 波动幅度 | 归因假设 |",
        "| --- | --- | --- | --- |",
    ]
    for ch in channels:
        if not isinstance(ch, dict):
            continue
        name = _safe_cell(ch.get("channel_name"))
        anomaly_type = _safe_cell(ch.get("anomaly_type"))
        fluctuation = _safe_cell(ch.get("fluctuation"))
        hypothesis = _safe_cell(ch.get("attribution_hypothesis"))
        lines.append(f"| {name} | {anomaly_type} | {fluctuation} | {hypothesis} |")

    if len(lines) == 2:
        return FormatTableOutput(result_table="未发现费用率环比波动超过20%的异常渠道。")

    return FormatTableOutput(result_table="\n".join(lines))