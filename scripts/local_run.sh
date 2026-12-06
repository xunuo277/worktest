#!/bin/bash
# 本地运行入口：把参数直接透传给 src/main.py，不做字符串拼接，避免引号/特殊字符问题。
set -euo pipefail

mode=""
node=""
input=""
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORK_DIR="${COZE_WORKSPACE_PATH:-$(dirname "$SCRIPT_DIR")}"
PYTHON_BIN="${PYTHON_BIN:-$(command -v python3 || command -v python || true)}"

usage() {
  cat <<'EOF'
用法: local_run.sh -m <模式> [-n <节点ID>] [-i <输入JSON>] [-h]

参数说明:
  -m <模式>        运行模式: http | flow | node | agent
  -n <节点ID>      节点ID（仅 node 模式需要，取值为图里的节点名，如 read_excel）
  -i <输入JSON>    输入数据，支持 JSON 字符串或纯文本；建议用单引号包裹整个 JSON
  -h               显示帮助

示例:
  bash scripts/local_run.sh -m flow -i '{"excel_file": {"url": "examples/sample_channel_sales.csv"}}'
  bash scripts/local_run.sh -m node -n read_excel -i '{"excel_file": {"url": "examples/sample_channel_sales.csv"}}'
  bash scripts/http_run.sh -p 5000    # 启动 HTTP 服务（端口用 -p 指定）
EOF
}

while getopts "m:n:i:h" opt; do
  case "$opt" in
    m) mode="$OPTARG" ;;
    n) node="$OPTARG" ;;
    i) input="$OPTARG" ;;
    h) usage; exit 0 ;;
    \?) echo "无效选项: -$OPTARG" >&2; usage; exit 2 ;;
    :) echo "选项 -$OPTARG 缺少参数值" >&2; usage; exit 2 ;;
  esac
done

if [ -z "$mode" ]; then
  echo "错误: 必须指定 -m 参数" >&2
  usage
  exit 2
fi

case "$mode" in
  http|flow|node|agent) ;;
  *) echo "错误: 不支持的运行模式 '$mode'（可选: http/flow/node/agent）" >&2; exit 2 ;;
esac

if [ "$mode" = "node" ] && [ -z "$node" ]; then
  echo "错误: node 模式必须指定 -n <节点ID>" >&2
  exit 2
fi

if [ -z "$PYTHON_BIN" ]; then
  echo "错误: 未找到 python，可设置 PYTHON_BIN 指定解释器路径" >&2
  exit 2
fi

# 加载环境变量（平台注入的 PGDATABASE_URL 等）；加载失败不阻断本地调试
if [ -f "${SCRIPT_DIR}/load_env.sh" ]; then
  echo "Loading environment variables..."
  # shellcheck disable=SC1091
  source "${SCRIPT_DIR}/load_env.sh" || echo "警告: 环境变量加载失败，继续使用当前 shell 环境" >&2
fi

args=(-m "$mode")
[ -n "$node" ] && args+=(-n "$node")
[ -n "$input" ] && args+=(-i "$input")

echo "Executing: $PYTHON_BIN ${WORK_DIR}/src/main.py ${args[*]}"
exec "$PYTHON_BIN" "${WORK_DIR}/src/main.py" "${args[@]}"
