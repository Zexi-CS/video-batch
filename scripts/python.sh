#!/bin/bash
# 优先仓库 .venv；否则回退系统 python3 + .pydeps（兼容本机旧装法）
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
if [ -x "$ROOT/.venv/bin/python3" ]; then
  export PATH="$ROOT/.venv/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
  unset PYTHONPATH
  exec "$ROOT/.venv/bin/python3" "$@"
fi
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
export PYTHONPATH="$ROOT/.pydeps:${PYTHONPATH}"
exec python3 "$@"
