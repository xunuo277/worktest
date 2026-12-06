#!/bin/bash
# 加载项目环境变量脚本
# 使用方式: source ./load_env.sh 或 . ./load_env.sh
#
# 说明：不要直接 `eval $(python ...)`，那样环境变量值里的换行/反引号会被当成
# shell 代码执行。这里先生成临时文件再 source，值里的特殊字符不会被二次解析。

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PYTHON_BIN="${PYTHON_BIN:-$(command -v python3 || command -v python || true)}"

if [ -z "$PYTHON_BIN" ]; then
  echo "# 跳过环境变量加载：未找到 python" >&2
  return 0 2>/dev/null || exit 0
fi

ENV_TMP_FILE="$(mktemp "${TMPDIR:-/tmp}/coze_env.XXXXXX")" || {
  echo "# 跳过环境变量加载：无法创建临时文件" >&2
  return 0 2>/dev/null || exit 0
}

if "$PYTHON_BIN" "$SCRIPT_DIR/load_env.py" >"$ENV_TMP_FILE"; then
  # shellcheck disable=SC1090
  source "$ENV_TMP_FILE"
else
  echo "# 跳过环境变量加载：load_env.py 执行失败（本地调试可忽略）" >&2
fi

rm -f "$ENV_TMP_FILE"
