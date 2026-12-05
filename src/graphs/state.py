from typing import Dict, List, Optional
from pydantic import BaseModel, Field


class GlobalState(BaseModel):
    """全局状态定义"""
    sales_description: str = Field(..., description="渠道销售数据描述文本")
    analysis_json: dict = Field(default={}, description="异常渠道分析结果JSON")
    result_table: str = Field(default="", description="异常渠道分析结果Markdown表格")


class GraphInput(BaseModel):
    """工作流的输入"""
    sales_description: str = Field(
        ...,
        description="渠道销售数据描述文本，包含各渠道费用率及环比波动信息",
    )


class GraphOutput(BaseModel):
    """工作流的输出"""
    result_table: str = Field(..., description="异常渠道分析结果表格（Markdown）")
    analysis_json: dict = Field(..., description="异常渠道分析结果结构化JSON")


class AnalyzeAnomalyInput(BaseModel):
    """渠道异常分析节点的输入"""
    sales_description: str = Field(..., description="渠道销售数据描述文本")


class AnalyzeAnomalyOutput(BaseModel):
    """渠道异常分析节点的输出"""
    analysis_json: dict = Field(
        ...,
        description=(
            "异常渠道分析结果JSON，结构为{'channels': ["
            "{'channel_name': '渠道名', 'anomaly_type': '费用率上升/下降', "
            "'fluctuation': '波动幅度', 'attribution_hypothesis': '待验证假设：...'}]}"
        ),
    )


class FormatTableInput(BaseModel):
    """表格格式化节点的输入"""
    analysis_json: dict = Field(..., description="异常渠道分析结果JSON")


class FormatTableOutput(BaseModel):
    """表格格式化节点的输出"""
    result_table: str = Field(..., description="Markdown格式的异常渠道分析表格")