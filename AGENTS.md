## 项目概述

- **名称**：渠道费用率异常分析工作流
- **功能**：上传渠道销售数据（Excel/CSV），读取并识别费用率环比波动超过 20% 的异常渠道，
  为每个渠道给出归因假设（标注为"待验证假设"），最终输出 Markdown 表格 + 结构化 JSON。
- **技术栈**：LangGraph（StateGraph）+ FastAPI + Pydantic v2 + pandas；模型调用走平台 `LLMClient`。
- **入口**：`src/main.py`（框架生成，支持 `-m http|flow|node|agent`）。

### 节点清单

| 节点名 | 文件位置 | 类型 | 功能描述 | 分支逻辑 | 配置文件 |
| --- | --- | --- | --- | --- | --- |
| read_excel | `src/graphs/nodes/read_excel_node.py` | task | 校验格式、读取 Excel/CSV、清洗空行空列、超长截断，解析为制表符表格文本 | - | - |
| analyze_anomaly | `src/graphs/nodes/analyze_anomaly_node.py` | agent | 解析渠道销售数据，找出费用率环比波动超 20% 的渠道并给出归因假设 | - | `config/analysis_llm_cfg.json` |
| format_table | `src/graphs/nodes/format_table_node.py` | task | 归一化 + 阈值兜底 + 排序，渲染为 Markdown 表格 | - | - |

**类型说明**：task（代码节点）/ agent（大模型）/ condition（条件分支）/ looparray（列表循环）/ loopcond（条件循环）

### 连线

`read_excel` → `analyze_anomaly` → `format_table` → `END`（线性 DAG，入口为 `read_excel`）。

### 状态契约（`src/graphs/state.py`）

| 类 | 关键字段 | 说明 |
| --- | --- | --- |
| `GraphInput` | `excel_file: File` | 工作流入参；`File.url` 支持本地路径或 http(s) URL |
| `GlobalState` | `excel_file / data_text / analysis_json / result_table` | 跨节点共享状态 |
| `GraphOutput` | `result_table: str`、`analysis_json: dict` | 工作流出参 |
| `AnalyzeAnomalyOutput` | `analysis_json = {"channels": [{channel_name, anomaly_type, fluctuation, attribution_hypothesis}]}` | LLM 节点输出契约，字段名改动需同步 `format_table` |

**约定**：可变默认值必须用 `Field(default_factory=...)`；节点 Output 类必须与函数返回类型一致，
否则 LangGraph 无法正确合并状态。

## 子图清单

无子图。

## 纯逻辑层

`src/graphs/nodes/anomaly_parsing.py` 不依赖 LangGraph / LLM SDK，负责：

- `extract_json_object(text)`：从模型输出中提取 JSON（兼容 ```json 代码块与夹带解释）；
- `parse_analysis_json(text)`：解析为 dict，失败返回 `{"channels": []}`；
- `fluctuation_value / format_fluctuation`：波动幅度统一为 `+25%` / `-30%` 口径；
- `normalize_channels(payload)`：字段归一化 + **阈值兜底**（绝对值未超过 20% 的剔除）；
- `sort_channels(channels)`：按波动幅度绝对值降序。

新增解析规则请放在这一层，并在 `tests/test_anomaly_parsing.py` 补用例。

## 技能使用

- 节点 `read_excel` 使用文件解析能力：`FileOps.read_bytes` + pandas（xlsx/xls/csv），
  失败时回退 `FileOps.extract_text`。`.xls` 需 `xlrd` 引擎。
- 节点 `analyze_anomaly` 使用大语言模型技能（`LLMClient.invoke`）。
  输出不是合法 JSON 时自动追加约束重试一次；仍失败**抛异常**，不返回空结果。
- 会话持久化使用 Postgres checkpointer；`PGDATABASE_URL` 缺失时退化为 `MemorySaver`。

## 开发约定

1. **不要吞异常**：解析失败、模型输出非法都要抛出，让调用方看到 5xx 而非"假空结果"。
2. **业务阈值双写**：提示词里写 20%，`normalize_channels` 里用代码再校验一次。
3. **大输入先裁剪**：`EXCEL_MAX_ROWS` / `EXCEL_MAX_CHARS` 控制喂给模型的文本量，截断必须留提示。
4. **改字段名要连带改**：`state.py` 契约 → 节点实现 → `config` 提示词 → README / 本文件。
5. **测试**：`python -m pytest tests -q`；纯逻辑单测不依赖 LangChain，不要给 `anomaly_parsing` 引入重依赖。
6. **脚本**：`scripts/*.sh` 使用 `set -euo pipefail`，参数用数组透传，禁止 `eval` 拼接命令。
