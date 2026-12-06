#!/bin/bash
# 打包前置：把依赖解析结果固化到 uv.lock，保证部署环境可复现。
set -eo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
WORK_DIR="${COZE_WORKSPACE_PATH:-$(dirname "$SCRIPT_DIR")}"

if ! command -v uv >/dev/null 2>&1; then
  echo "[pack] 未找到 uv，跳过锁定依赖（部署环境将按 pyproject.toml 解析）" >&2
  exit 0
fi

cd "$WORK_DIR"
echo "[pack] locking dependencies -> ${WORK_DIR}/uv.lock"
uv lock
echo "[pack] done"
