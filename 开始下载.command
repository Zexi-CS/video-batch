#!/bin/bash
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT" || exit 1
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
export BATCH_OPEN=1
if [ -x "$ROOT/.venv/bin/python3" ]; then
  "$ROOT/.venv/bin/python3" batch_download.py "$@"
  status=$?
else
  export PYTHONPATH="$ROOT/.pydeps:${PYTHONPATH}"
  python3 batch_download.py "$@"
  status=$?
fi
echo
if [[ $# -eq 0 ]]; then
  read -r -p "按回车关闭窗口"
fi
exit $status
