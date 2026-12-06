#!/bin/bash
# 启动 HTTP 服务（FastAPI + uvicorn）。平台部署时的默认启动脚本。
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORK_DIR="${COZE_WORKSPACE_PATH:-$(dirname "$SCRIPT_DIR")}"
PORT="${DEPLOY_RUN_PORT:-5000}"
PYTHON_BIN="${PYTHON_BIN:-$(command -v python3 || command -v python || true)}"

usage() {
  cat <<'EOF'
用法: http_run.sh [-p <端口>] [-h]

  -p <端口>   监听端口，默认取 DEPLOY_RUN_PORT，未设置时为 5000
  -h          显示帮助
EOF
}

while getopts "p:h" opt; do
  case "$opt" in
    p) PORT="$OPTARG" ;;
    h) usage; exit 0 ;;
    \?) echo "无效选项: -$OPTARG" >&2; usage; exit 2 ;;
    :) echo "选项 -$OPTARG 缺少参数值" >&2; usage; exit 2 ;;
  esac
done

# 端口必须是正整数，避免把空值/非法值传给 uvicorn
if ! [[ "$PORT" =~ ^[0-9]+$ ]]; then
  echo "错误: 端口必须是数字，当前值: '$PORT'" >&2
  exit 2
fi

if [ -z "$PYTHON_BIN" ]; then
  echo "错误: 未找到 python，可设置 PYTHON_BIN 指定解释器路径" >&2
  exit 2
fi

# 激活 .venv（devbox 环境），deploy 无 .venv 则跳过
if [ -f "${WORK_DIR}/.venv/bin/activate" ]; then
  # shellcheck disable=SC1091
  source "${WORK_DIR}/.venv/bin/activate"
fi

# uvicorn 以 "main:app" 字符串导入应用，需要 src 在 sys.path 上
export PYTHONPATH="${WORK_DIR}/src${PYTHONPATH:+:${PYTHONPATH}}"

echo "Starting HTTP server on port ${PORT} (workspace: ${WORK_DIR})"
exec "$PYTHON_BIN" "${WORK_DIR}/src/main.py" -m http -p "$PORT"
