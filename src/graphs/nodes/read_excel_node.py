from langchain_core.runnables import RunnableConfig
from langgraph.runtime import Runtime

from coze_coding_utils.runtime_ctx.context import Context
from graphs.state import ReadExcelInput, ReadExcelOutput
from utils.file.file import FileOps


def read_excel_node(
    state: ReadExcelInput,
    config: RunnableConfig,
    runtime: Runtime[Context],
) -> ReadExcelOutput:
    """
    title: 读取Excel数据
    desc: 读取上传的渠道销售数据Excel文件，解析为表格数据文本供后续分析
    """
    ctx = runtime.context

    data_text = FileOps.extract_text(state.excel_file)

    # FileOps 解析失败时返回带标记的错误文本而非抛异常，需显式检测
    error_marks = ("[FileOps Error]", "[解析失败]", "[解析库缺失]", "[暂不支持解析该文档格式]")
    if not data_text or data_text.strip().startswith(error_marks):
        raise Exception(f"Excel文件读取失败: {(data_text or '空内容')[:200]}")

    return ReadExcelOutput(data_text=data_text.strip())