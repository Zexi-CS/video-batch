#!/bin/bash
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
export PYTHONUNBUFFERED=1
export COLLECT_OUTPUT="$HOME/Desktop/批量下载"
cd "/Users/mac/Desktop/未命名文件夹/video-batch" || exit 1
export PYTHONPATH="$(pwd)/.pydeps:${PYTHONPATH}"
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/Library/Caches/ms-playwright}"
mkdir -p "$COLLECT_OUTPUT"
# if already healthy, stay idle watching
while true; do
  if curl -sf --max-time 1 "http://127.0.0.1:8765/api/health" >/dev/null; then
    sleep 5
    continue
  fi
  for pid in $(lsof -tiTCP:8765 -sTCP:LISTEN 2>/dev/null); do
    kill "$pid" 2>/dev/null || true
  done
  sleep 0.4
  exec python3 serve.py
done
