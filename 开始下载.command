#!/bin/bash
cd "$(dirname "$0")"
export PATH="/opt/homebrew/bin:/usr/local/bin:$PATH"
export BATCH_OPEN=1
python3 batch_download.py "$@"
status=$?
echo
if [[ $# -eq 0 ]]; then
  read -r -p "按回车关闭窗口"
fi
exit $status
