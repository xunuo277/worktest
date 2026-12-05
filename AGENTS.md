## 项目概述
- **名称**: 渠道费用率异常分析工作流
- **功能**: 上传渠道销售数据 Excel 文件，自动读取并识别费用率环比波动超过20%的异常渠道，给出归因假设（待验证假设），输出为 Markdown 表格。

### 节点清单
| 节点名 | 文件位置 | 类型 | 功能描述 | 分支逻辑 | 配置文件 |
|-------|---------|------|---------|---------|---------|
| read_excel | `nodes/read_excel_node.py` | task | 读取上传的 Excel 文件并解析为表格数据文本 | - | - |
| analyze_anomaly | `nodes/analyze_anomaly_node.py` | agent | 解析渠道销售数据，找出费用率环比波动超20%的渠道并给出归因假设 | - | `config/analysis_llm_cfg.json` |
| format_table | `nodes/format_table_node.py` | task | 将异常渠道分析结果渲染为Markdown表格 | - | - |

**类型说明**: task(task节点) / agent(大模型) / condition(条件分支) / looparray(列表循环) / loopcond(条件循环)

## 子图清单
无子图。

## 技能使用
- 节点 `read_excel` 使用文件解析能力（FileOps.extract_text，支持 xlsx/xls/csv）。
- 节点 `analyze_anomaly` 使用大语言模型技能（LLM）。