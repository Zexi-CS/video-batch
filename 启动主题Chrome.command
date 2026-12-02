#!/bin/bash
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
CDP_PORT="${THEME_CDP_PORT:-9222}"
CHROME="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
SRC="$HOME/Library/Application Support/Google/Chrome"
DST="$HOME/Library/Application Support/Google/ChromeThemeBatch"

if [ ! -x "$CHROME" ]; then
  echo "找不到 Google Chrome：$CHROME"
  read -r -p "按回车关闭窗口"
  exit 1
fi

echo "将重启 Chrome，并打开调试口 :$CDP_PORT"
echo "方式 B 会挂接这个 Chrome，与方式 A 共用同一套登录态（档案同步副本）。"
echo "请先保存好未保存的网页内容。"
echo
read -r -p "确认重启 Chrome？[y/N] " ans
case "$ans" in
  y|Y|yes|YES) ;;
  *) echo "已取消"; read -r -p "按回车关闭窗口"; exit 0 ;;
esac

osascript -e 'tell application "Google Chrome" to quit' >/dev/null 2>&1 || true
for _ in $(seq 1 20); do
  if ! pgrep -x "Google Chrome" >/dev/null 2>&1; then
    break
  fi
  sleep 0.4
done
pkill -x "Google Chrome" >/dev/null 2>&1 || true
sleep 1

mkdir -p "$DST/Default"
echo "正在同步登录档案到主题专用目录…"
rsync -a \
  --exclude='ShaderCache' \
  --exclude='GrShaderCache' \
  --exclude='GraphiteDawnCache' \
  --exclude='BrowserMetrics*' \
  --exclude='Crashpad' \
  --exclude='Safe Browsing' \
  --exclude='Code Cache' \
  --exclude='GPUCache' \
  --exclude='Service Worker/CacheStorage' \
  "$SRC/Default/" "$DST/Default/"
cp -f "$SRC/Local State" "$DST/Local State" 2>/dev/null || true
touch "$DST/First Run"

# 用 open 交给 LaunchServices，避免终端关掉后 Chrome 被带走
open -na "Google Chrome" --args \
  --remote-debugging-port="$CDP_PORT" \
  --remote-allow-origins='*' \
  --user-data-dir="$DST" \
  --profile-directory=Default \
  --no-first-run \
  --no-default-browser-check

ok=0
for _ in $(seq 1 40); do
  if curl -sf --max-time 1 "http://127.0.0.1:${CDP_PORT}/json/version" >/dev/null; then
    ok=1
    break
  fi
  sleep 0.25
done

if [ "$ok" = 1 ]; then
  echo
  echo "Chrome 调试口已就绪: http://127.0.0.1:${CDP_PORT}"
  echo "方式 B 现在会挂接这个 Chrome（与网页扩展同一会话）。"
  echo "可继续用主题下载 /api/theme-jobs。"
else
  echo
  echo "启动失败，日志: /tmp/chrome-theme-cdp.log"
  tail -n 40 /tmp/chrome-theme-cdp.log 2>/dev/null || true
fi
echo
read -r -p "按回车关闭窗口"
