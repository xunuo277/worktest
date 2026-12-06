#!/bin/bash
# 依赖安装脚本：devbox 装到 .venv，deploy 装到 PIP_TARGET。
set -eo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORK_DIR="${COZE_WORKSPACE_PATH:-$(dirname "$SCRIPT_DIR")}"

if ! command -v uv >/dev/null 2>&1; then
  echo "[setup] 未找到 uv，请先安装：https://docs.astral.sh/uv/getting-started/installation/" >&2
  exit 1
fi

# 始终在仓库根目录执行，避免在别的目录调用时找不到 pyproject.toml / uv.lock
cd "$WORK_DIR"

# 初始化目录（仅 devbox 环境需要 assets 目录）
if [ "${COZE_PROJECT_ENV:-}" = "DEV" ] && [ -n "${COZE_WORKSPACE_PATH:-}" ]; then
  mkdir -p "${COZE_WORKSPACE_PATH}/assets"
fi

if [ -n "${PIP_TARGET:-}" ]; then
  echo "[setup] Deploy mode (uv): installing to PIP_TARGET=$PIP_TARGET"
  uv export --frozen --no-hashes --no-dev | uv pip install --no-cache --target "$PIP_TARGET" -r -
else
  echo "[setup] Devbox mode (uv): installing to .venv"
  # lock 与 pyproject 不一致时 --frozen 会失败，回退到普通 sync 重新解析
  if [ -f "uv.lock" ]; then
    uv sync --frozen || { echo "[setup] uv.lock 与 pyproject.toml 不一致，重新解析依赖"; uv sync; }
  else
    uv sync
  fi
  mkdir -p .venv
  touch .venv/.uv_ready
fi
