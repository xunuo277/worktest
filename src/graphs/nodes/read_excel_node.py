import os
from io import BytesIO

import pandas as pd
from langchain_core.runnables import RunnableConfig
from langgraph.runtime import Runtime

from coze_coding_utils.runtime_ctx.context import Context
from graphs.state import ReadExcelInput, ReadExcelOutput
from utils.file.file import FileOps, infer_file_category

# 支持的文件后缀（FileOps 对 csv 也有兜底解析，这里仅做前置校验）
SUPPORTED_EXTS = {".xlsx", ".xls", ".csv"}

# 参与分析的最大数据行数与最大字符数：
# 表格原始文本远超模型上下文时会直接报错或被截断，这里先做可控裁剪。
MAX_ROWS = int(os.getenv("EXCEL_MAX_ROWS", "500"))
MAX_DATA_CHARS = int(os.getenv("EXCEL_MAX_CHARS", "20000"))

# FileOps 解析失败时返回带标记的错误文本而非抛异常，需显式检测
ERROR_MARKS = ("[FileOps Error]", "[解析失败]", "[解析库缺失]", "[暂不支持解析该文档格式]")


def _read_dataframe(content: bytes, ext: str) -> pd.DataFrame:
    """把 Excel/CSV 字节流读成 DataFrame，并对 CSV 做多编码兜底。"""
    if ext == ".csv":
        last_error: Exception | None = None
        for encoding in ("utf-8-sig", "gb18030"):
            try:
                return pd.read_csv(BytesIO(content), encoding=encoding)
            except (UnicodeDecodeError, pd.errors.ParserError) as exc:
                last_error = exc
        raise ValueError(f"CSV 解析失败（已尝试 utf-8-sig / gb18030）: {last_error}")

    try:
        return pd.read_excel(BytesIO(content))
    except ImportError as exc:
        # .xls（旧版 Excel）需要 xlrd，项目默认不安装
        raise RuntimeError(
            f"无法解析 {ext} 文件，请确认已安装对应引擎（.xls 需 xlrd，.xlsx 需 openpyxl）: {exc}"
        ) from exc


def _dataframe_to_text(content: bytes, ext: str) -> str:
    """DataFrame -> 供模型阅读的紧凑文本（制表符分隔，保留表头）。"""
    df = _read_dataframe(content, ext)
    # 去掉全空的行/列，避免模型把空列当成有效字段
    df = df.dropna(how="all").dropna(axis=1, how="all")
    # 重名列会导致后续取值歧义
    df = df.loc[:, ~df.columns.duplicated()]
    df = df.fillna("")

    total_rows = len(df)
    notes: list[str] = []
    if total_rows > MAX_ROWS:
        df = df.head(MAX_ROWS)
        notes.append(f"[注意] 原始数据共 {total_rows} 行，仅前 {MAX_ROWS} 行参与本次分析。")

    text = df.to_csv(sep="\t", index=False).strip()
    if len(text) > MAX_DATA_CHARS:
        text = text[:MAX_DATA_CHARS].rstrip()
        notes.append(f"[注意] 数据文本超过 {MAX_DATA_CHARS} 字符上限，已截断，分析范围仅覆盖截断前内容。")

    return "\n".join([*notes, text]).strip()


def read_excel_node(
    state: ReadExcelInput,
    config: RunnableConfig,
    runtime: Runtime[Context],
) -> ReadExcelOutput:
    """
    title: 读取Excel数据
    desc: 读取上传的渠道销售数据Excel文件，解析为表格数据文本供后续分析
    """
    _ctx = runtime.context

    file_obj = state.excel_file
    _, ext = infer_file_category(file_obj.url)
    ext = (ext or "").lower()
    if ext and ext not in SUPPORTED_EXTS:
        raise ValueError(
            f"文件格式不支持: {ext}。请上传 {' / '.join(sorted(SUPPORTED_EXTS))} 格式的渠道销售数据。"
        )

    try:
        data_text = _dataframe_to_text(FileOps.read_bytes(file_obj), ext)
    except Exception as exc:  # 兜底：走 FileOps 的通用文本提取（例如非常规编码的文本表格）
        fallback = FileOps.extract_text(file_obj)
        if not fallback or fallback.strip().startswith(ERROR_MARKS):
            raise RuntimeError(f"Excel文件读取失败: {str(exc)[:200]}") from exc
        data_text = fallback.strip()

    if not data_text or data_text.startswith(ERROR_MARKS):
        raise RuntimeError(f"Excel文件读取失败: {(data_text or '空内容')[:200]}")

    return ReadExcelOutput(data_text=data_text)
