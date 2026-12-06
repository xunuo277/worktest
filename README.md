# 渠道费用率异常分析工作流

[![CI](https://github.com/xunuo277/worktest/actions/workflows/ci.yml/badge.svg)](https://github.com/xunuo277/worktest/actions/workflows/ci.yml)

上传一份渠道销售数据（Excel / CSV），自动找出**费用率环比波动超过 20%** 的异常渠道，
为每个渠道给出一个**待验证的归因假设**，最后输出一张可直接贴进周报的 Markdown 表格。

> 定位：面向经营分析场景的"数据 → 结论"小工作流。规则计算交给 LLM 读懂表格，
> 结果清洗与阈值校验交给代码兜底，避免模型"编数据"或"漏异常"直接流到业务方。

---

## 目录

- [它解决什么问题](#它解决什么问题)
- [工作流结构](#工作流结构)
- [输入数据要求](#输入数据要求)
- [判定口径](#判定口径)
- [目录结构](#目录结构)
- [快速开始](#快速开始)
- [HTTP 接口](#http-接口)
- [配置项](#配置项)
- [开发与测试](#开发与测试)
- [故障排查](#故障排查)
- [已知限制与后续计划](#已知限制与后续计划)

---

## 它解决什么问题

渠道费用率（费用 ÷ 销售额）月度波动是经营复盘的固定动作，但人工翻表容易漏看、也难统一口径。
这个工作流把流程固化成三步：

1. 解析表格，拿到每个渠道的销售额、费用、费用率；
2. 计算费用率环比波动，筛出绝对值 **> 20%** 的渠道；
3. 结合数据里出现的线索（投放增加、折扣加深、活动促销、结算口径调整等）给出归因假设。

输出是结构化的 JSON + Markdown 表格，既不丢机器可读性，也能直接进人看的文档。

## 工作流结构

```mermaid
flowchart LR
    A["excel_file<br/>(xlsx / xls / csv)"] --> B["read_excel<br/>解析为制表符表格文本"]
    B --> C["analyze_anomaly<br/>LLM：算环比 → 筛 >20% → 归因假设"]
    C --> D["format_table<br/>归一化 → 按波动幅度排序 → Markdown"]
    D --> E["result_table<br/>analysis_json"]
```

| 节点 | 类型 | 输入 | 输出 | 说明 |
| --- | --- | --- | --- | --- |
| `read_excel` | task | `excel_file` | `data_text` | 校验格式、清洗空行空列、超长数据截断并留提示 |
| `analyze_anomaly` | agent | `data_text` | `analysis_json` | 提示词见 `config/analysis_llm_cfg.json`；输出非 JSON 会自动重试一次，仍失败则报错而不是静默返回空 |
| `format_table` | task | `analysis_json` | `result_table` | 二次归一化 + 阈值兜底 + 按波动幅度绝对值降序渲染 |

三个节点构成线性 DAG，无分支、无子图。

## 输入数据要求

表格第一行为表头，需能识别出以下语义列（列名可变化，按语义匹配）：

| 语义 | 常见列名 | 是否必需 |
| --- | --- | --- |
| 渠道 | `渠道` / `渠道名` / `渠道名称` | 必需 |
| 金额规模 | `销售额` / `收入` / `GMV` | 与「费用」同时存在时可推导费用率 |
| 费用 | `费用` / `费用额` / `投入` | 同上 |
| 费用率 | `费用率` / `费率` | 与上期值同时存在时可直接算环比 |
| 环比 | `费用率_上期` / `费用率_本期` / `费用率环比` | 至少一种口径 |

示例文件：[`examples/sample_channel_sales.csv`](examples/sample_channel_sales.csv)

```csv
渠道,销售额(万元),费用(万元),上期费用率,本期费用率
天猫,1200.0,122.4,8.0%,10.2%
抖音,640.0,57.6,12.0%,9.0%
```

该样本中天猫（+27.5%）、抖音（-25.0%）、唯品会（+40.7%）应被判为异常；
`社区团购` 缺上期费用率，按规则跳过而不会被硬凑一个结论。

## 判定口径

- **费用率** = 费用 ÷ 销售额 × 100%
- **环比波动幅度** = (本期费用率 − 上期费用率) ÷ |上期费用率| × 100%，上涨为正、下降为负
- **异常阈值**：波动幅度绝对值 **严格大于 20%**（恰为 20% 不算异常）
- **双重保障**：阈值既写在提示词里，也在 `normalize_channels()` 里用代码再过滤一次；
  波动幅度解析失败的条目会保留（宁可多报，也不误删真实异常）
- **排序**：表格按波动幅度绝对值从大到小排，先看偏离最狠的渠道

## 目录结构

```text
.
├── .coze                      # Coze 平台构建/运行/打包指令
├── .github/workflows/ci.yml   # CI：语法检查 + 纯逻辑单测
├── AGENTS.md                  # 给 AI/协作者的架构与约定说明
├── config/
│   └── analysis_llm_cfg.json  # LLM 参数 + system/user prompt（改分析逻辑先看这里）
├── examples/
│   └── sample_channel_sales.csv
├── scripts/
│   ├── setup.sh               # 安装依赖（devbox → .venv / deploy → PIP_TARGET）
│   ├── local_run.sh           # 本地跑 flow / node / agent
│   ├── http_run.sh            # 启动 HTTP 服务
│   ├── pack.sh                # 锁定依赖（uv lock）
│   ├── load_env.sh            # 加载平台注入的环境变量
│   └── load_env.py
├── src/
│   ├── main.py                # FastAPI 入口（框架生成，含 /run /stream_run 等路由）
│   ├── graphs/
│   │   ├── graph.py           # 组装 StateGraph
│   │   ├── state.py           # 全局 State 与各节点 Input/Output 契约
│   │   └── nodes/
│   │       ├── read_excel_node.py
│   │       ├── analyze_anomaly_node.py
│   │       ├── format_table_node.py
│   │       └── anomaly_parsing.py   # 纯逻辑：JSON 提取 / 归一化 / 排序（可单测）
│   ├── storage/               # 数据库、checkpointer、S3
│   └── utils/file/file.py     # File 模型与 FileOps（下载、文本提取、文档解析）
├── tests/
│   └── test_anomaly_parsing.py
├── pyproject.toml
└── uv.lock
```

## 快速开始

### 1. 环境要求

- Python 3.12+
- [uv](https://docs.astral.sh/uv/getting-started/installation/)（依赖管理，可用 `pip` 替代但不推荐）

### 2. 安装依赖

```bash
bash scripts/setup.sh          # 等价于 uv sync，装到 .venv
# 或
uv sync
```

### 3. 跑一次完整流程

```bash
bash scripts/local_run.sh -m flow \
  -i '{"excel_file": {"url": "examples/sample_channel_sales.csv"}}'
```

`excel_file.url` 支持本地路径与 `http(s)` URL。输出形如：

```json
{
  "result_table": "| 渠道名 | 异常类型 | 波动幅度 | 归因假设 |\n| --- | --- | --- | --- |\n| 唯品会 | 费用率上升 | +40.7% | 待验证假设：... |",
  "analysis_json": { "channels": [{ "channel_name": "唯品会", "anomaly_type": "费用率上升", "fluctuation": "+40.7%", "attribution_hypothesis": "待验证假设：..." }] },
  "run_id": "..."
}
```

### 4. 只跑某个节点（调试用）

```bash
bash scripts/local_run.sh -m node -n read_excel \
  -i '{"excel_file": {"url": "examples/sample_channel_sales.csv"}}'

bash scripts/local_run.sh -m node -n format_table \
  -i '{"analysis_json": {"channels": [{"channel_name": "天猫", "fluctuation": "+27.5%"}]}}'
```

节点名即 `src/graphs/graph.py` 中 `add_node` 的第一个参数。调试单节点不需要调用模型，
适合快速验证解析与渲染逻辑。

### 5. 启动 HTTP 服务

```bash
bash scripts/http_run.sh -p 5000     # 或 DEPLOY_RUN_PORT=5000 bash scripts/http_run.sh
curl http://127.0.0.1:5000/health
```

### 6. 关于模型凭证

`analyze_anomaly` 通过 Coze 平台的 `LLMClient`（工作负载身份）调用模型。
在平台内运行时凭证由运行时注入；本地仅需**跑通前两个节点**时可只用 `-m node`。
若要在本地跑完整 `flow`，需先让 `scripts/load_env.sh` 能取到平台环境变量
（依赖 `COZE_WORKSPACE_PATH` 与平台身份），否则该节点会因模型调用失败而报错。

## HTTP 接口

| 方法 | 路径 | 用途 |
| --- | --- | --- |
| POST | `/run` | 同步执行整条工作流，返回最终结果 |
| POST | `/stream_run` | SSE 流式执行，便于前端展示进度 |
| POST | `/node_run/{node_id}` | 执行单个节点 |
| POST | `/async_run` | 提交异步任务，返回 task_id |
| GET | `/task/{task_id}` | 查询异步任务状态与结果 |
| POST | `/cancel/{run_id}` | 取消执行中的任务 |
| GET | `/graph_parameter` | 返回图入参/出参的 JSON Schema |
| GET | `/health` | 健康检查 |
| POST | `/v1/chat/completions` | OpenAI 兼容入口（框架提供） |

同步执行示例：

```bash
curl -X POST http://127.0.0.1:5000/run \
  -H "Content-Type: application/json" \
  -d '{"excel_file": {"url": "examples/sample_channel_sales.csv"}}'
```

单节点示例：

```bash
curl -X POST http://127.0.0.1:5000/node_run/format_table \
  -H "Content-Type: application/json" \
  -d '{"analysis_json": {"channels": [{"channel_name": "抖音", "fluctuation": "-25%"}]}}'
```

可通过请求头 `x-run-id` 指定 run_id，便于后续用 `/cancel/{run_id}` 精确取消。

## 配置项

### 模型与提示词：`config/analysis_llm_cfg.json`

| 字段 | 说明 |
| --- | --- |
| `config.model` | 模型名，默认 `doubao-seed-2-0-pro-260215` |
| `config.temperature` | 默认 `0.1`，分析类任务不需要发散 |
| `config.top_p` / `max_completion_tokens` / `thinking` | 采样与推理开关 |
| `sp` | system prompt：角色、口径、约束、输出格式、示例 |
| `up` | user prompt 模板，用 Jinja2 渲染，`{{ data_text }}` 注入表格文本 |

改分析逻辑优先改 `sp`（口径、归因要求），改传参结构改 `up`。

### 环境变量

| 变量 | 默认值 | 作用 |
| --- | --- | --- |
| `COZE_WORKSPACE_PATH` | 空（回退到仓库根目录） | 工作区根路径，用于定位 `config/` 等资源 |
| `EXCEL_MAX_ROWS` | `500` | 参与分析的最大行数，超出会截断并提示 |
| `EXCEL_MAX_CHARS` | `20000` | 表格文本最大字符数，控制模型上下文占用 |
| `ANOMALY_THRESHOLD_PCT` | `20` | 异常阈值（百分数绝对值），代码与文档共用 |
| `MAX_FILE_SIZE` | `104857600` | 单文件大小上限（字节），默认 100MB |
| `PGDATABASE_URL` | 空 | 会话持久化数据库；未配置时 checkpointer 退化为内存实现 |
| `DEPLOY_RUN_PORT` | `5000` | HTTP 服务默认端口 |
| `PYTHON_BIN` | 自动探测 | 指定 python 解释器路径 |

## 开发与测试

```bash
python -m pytest tests -q        # 纯逻辑单测，无需 LangChain / 模型 / 数据库
python -m compileall -q src      # 语法检查（CI 同款）
```

`src/graphs/nodes/anomaly_parsing.py` 刻意不依赖框架：JSON 提取、波动幅度解析、
归一化与排序都在这里，因此可以脱离运行环境做单测。新增解析规则时优先放这一层，
并在 `tests/` 补用例。

### 新增一个节点

1. 在 `src/graphs/state.py` 定义 `XxxInput` / `XxxOutput`（Pydantic，字段写清 `description`）；
2. 在 `src/graphs/nodes/xxx_node.py` 实现 `def xxx_node(state, config, runtime) -> XxxOutput`；
3. 在 `src/graphs/graph.py` `add_node` + `add_edge` 接线（需要模型就加 `metadata={"type": "agent", "llm_cfg": ...}`）；
4. 同步更新 `AGENTS.md` 的节点清单。

### 约定

- 节点内**不要吞异常**：解析失败、模型输出不合法都要抛出，让调用方看到 5xx 而不是"假空结果"；
- 可变默认值用 `field(default_factory=...)`；
- 文件名/字段名变更时，同时改 `AGENTS.md` 与本 README。

## 故障排查

| 现象 | 原因与处理 |
| --- | --- |
| `文件格式不支持: .txt` | 只接受 xlsx / xls / csv，确认上传文件后缀 |
| `Excel文件读取失败: [解析失败] ...` | 文件损坏、被加密，或 `.xls` 缺少 `xlrd` 引擎；可转存为 `.xlsx` 或 `uv add xlrd` |
| `模型返回结果无法解析为 JSON` | 模型输出被截断或夹带解释；已自动重试一次，仍失败请降低 `EXCEL_MAX_ROWS` 或检查 `max_completion_tokens` |
| 结果永远是"未发现异常" | 检查输入里是否真的有本期/上期两列；确认 `ANOMALY_THRESHOLD_PCT` 未被改大 |
| 启动时数据库连接失败 | 未配置 `PGDATABASE_URL` 时 checkpointer 会退化为内存实现，不影响 `/run`；异步任务相关接口不可用 |
| `找不到 config/analysis_llm_cfg.json` | 设置 `COZE_WORKSPACE_PATH` 指向仓库根目录，或在仓库内运行脚本 |

## 已知限制与后续计划

- `src/main.py` 由 Coze 平台生成，本仓库未改动。其中 `GraphService.graph_inout_schema()`
  在 `builder` 缺失时会引用不存在的 `self.graph`，导致 `/graph_parameter` 返回 500；
  若平台侧允许，可改为先取 `graph = self._get_graph()` 再调用 `graph.get_input_schema()`。
- 异常判定依赖"本期/上期"两组费用率；只有单期快照时无法计算环比（会返回空结果）。
- 归因假设是**假设**，没有做数据验证闭环；后续可接投放明细、活动日历做交叉验证。
- 大表只取前 `EXCEL_MAX_ROWS` 行，未做分页/分批分析。
- 计划：结果落库留痕、按渠道维度做趋势图、把阈值做成入参而非全局配置。

## License

未声明许可证。如需对外复用，请先补充 `LICENSE` 文件。
