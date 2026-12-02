#!/bin/bash
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT" || exit 1
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/Library/Caches/ms-playwright}"
export PYTHONUNBUFFERED=1

THEME="${1:-}"
if [ -z "$THEME" ]; then
  echo "用法："
  echo "  主题下载.command \"猫咪教程\""
  echo "  主题下载.command \"猫咪\" --platforms YouTube,B站,抖音 --limit 6 --enqueue"
  echo "  主题下载.command --login 抖音"
  read -r -p "按回车关闭窗口"
  exit 1
fi

shift || true
if [ -x "$ROOT/.venv/bin/python3" ]; then
  "$ROOT/.venv/bin/python3" theme_cli.py "$THEME" "$@"
else
  export PYTHONPATH="$ROOT/.pydeps:${PYTHONPATH}"
  python3 theme_cli.py "$THEME" "$@"
fi
echo
read -r -p "按回车关闭窗口"
