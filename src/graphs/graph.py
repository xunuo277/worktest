from langgraph.graph import END, StateGraph

from graphs.nodes.analyze_anomaly_node import analyze_anomaly_node
from graphs.nodes.format_table_node import format_table_node
from graphs.nodes.read_excel_node import read_excel_node
from graphs.state import GlobalState, GraphInput, GraphOutput

# **重要**：一定要指定图的入参（input_schema=图的入参结构）,图的出参（output_schema=图的出参结构）
builder = StateGraph(GlobalState, input_schema=GraphInput, output_schema=GraphOutput)

# 添加节点：task 节点（读取Excel数据）
builder.add_node("read_excel", read_excel_node)
# 添加节点：Agent 节点（分析异常渠道），通过 metadata 注入 LLM 配置
builder.add_node(
    "analyze_anomaly",
    analyze_anomaly_node,
    metadata={"type": "agent", "llm_cfg": "config/analysis_llm_cfg.json"},
)
# 添加节点：task 节点（结果表格化）
builder.add_node("format_table", format_table_node)

# 设置入口点
builder.set_entry_point("read_excel")

# 添加边（线性 DAG）
builder.add_edge("read_excel", "analyze_anomaly")
builder.add_edge("analyze_anomaly", "format_table")
builder.add_edge("format_table", END)

# 编译图
main_graph = builder.compile()