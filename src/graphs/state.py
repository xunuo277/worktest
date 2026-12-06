from typing import Any, Dict

from pydantic import BaseModel, Field

from utils.file.file import File


class GlobalState(BaseModel):
    """全局状态定义"""
    excel_file: File = Field(..., description="渠道销售数据Excel文件")
    data_text: str = Field(default="", description="Excel解析出的渠道销售数据表格文本")
    # 可变默认值必须用 default_factory，否则多个实例会共享同一个 dict
    analysis_json: Dict[str, Any] = Field(
        default_factory=dict, description="异常渠道分析结果JSON"
    )
    result_table: str = Field(default="", description="异常渠道分析结果Markdown表格")


class GraphInput(BaseModel):
    """工作流的输入"""
    excel_file: File = Field(..., description="渠道销售数据Excel文件（xlsx/xls/csv）")


class GraphOutput(BaseModel):
    """工作流的输出"""
    result_table: str = Field(..., description="异常渠道分析结果表格（Markdown）")
    analysis_json: Dict[str, Any] = Field(..., description="异常渠道分析结果结构化JSON")


class ReadExcelInput(BaseModel):
    """Excel读取节点的输入"""
    excel_file: File = Field(..., description="渠道销售数据Excel文件")


class ReadExcelOutput(BaseModel):
    """Excel读取节点的输出"""
    data_text: str = Field(..., description="Excel解析出的渠道销售数据表格文本")


class AnalyzeAnomalyInput(BaseModel):
    """渠道异常分析节点的输入"""
    data_text: str = Field(..., description="Excel解析出的渠道销售数据表格文本")


class AnalyzeAnomalyOutput(BaseModel):
    """渠道异常分析节点的输出"""
    analysis_json: Dict[str, Any] = Field(
        ...,
        description=(
            "异常渠道分析结果JSON，结构为{'channels': ["
            "{'channel_name': '渠道名', 'anomaly_type': '费用率上升/下降', "
            "'fluctuation': '波动幅度', 'attribution_hypothesis': '待验证假设：...'}]}"
        ),
    )


class FormatTableInput(BaseModel):
    """表格格式化节点的输入"""
    analysis_json: Dict[str, Any] = Field(..., description="异常渠道分析结果JSON")


class FormatTableOutput(BaseModel):
    """表格格式化节点的输出"""
    result_table: str = Field(..., description="Markdown格式的异常渠道分析表格")
