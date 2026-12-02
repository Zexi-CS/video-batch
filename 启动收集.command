#!/bin/bash
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
ROOT="$(cd "$(dirname "$0")" && pwd)"
LABEL="gui/$(id -u)/com.video-batch.collect"
PLIST="$HOME/Library/LaunchAgents/com.video-batch.collect.plist"
WRAPPER="$HOME/Library/Application Support/video-batch/run_collect_service.sh"

mkdir -p "$HOME/Desktop/批量下载" "$HOME/Library/Application Support/video-batch" "$HOME/Library/Logs/video-batch"

cat > "$WRAPPER" <<EOF
#!/bin/bash
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
export PYTHONUNBUFFERED=1
export COLLECT_OUTPUT="\$HOME/Desktop/批量下载"
cd "$ROOT" || exit 1
export PLAYWRIGHT_BROWSERS_PATH="\${PLAYWRIGHT_BROWSERS_PATH:-\$HOME/Library/Caches/ms-playwright}"
mkdir -p "\$COLLECT_OUTPUT"
if [ -x "$ROOT/.venv/bin/python3" ]; then
  exec "$ROOT/.venv/bin/python3" serve.py
fi
export PYTHONPATH="\$(pwd)/.pydeps:\${PYTHONPATH}"
exec python3 serve.py
EOF
chmod +x "$WRAPPER"

# 清理旧版 Label（若有）
launchctl bootout "gui/$(id -u)/com.miya.video-batch-collect" 2>/dev/null || true
rm -f "$HOME/Library/LaunchAgents/com.miya.video-batch-collect.plist" 2>/dev/null || true

cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>com.video-batch.collect</string>
  <key>ProgramArguments</key>
  <array>
    <string>/bin/bash</string>
    <string>$WRAPPER</string>
  </array>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
  <key>ThrottleInterval</key>
  <integer>3</integer>
  <key>StandardOutPath</key>
  <string>$HOME/Library/Logs/video-batch/out.log</string>
  <key>StandardErrorPath</key>
  <string>$HOME/Library/Logs/video-batch/err.log</string>
</dict>
</plist>
EOF

alive() {
  curl -sf --max-time 1 "http://127.0.0.1:8765/api/health" >/dev/null
}

if ! alive; then
  launchctl bootout "$LABEL" 2>/dev/null || true
  launchctl bootstrap "gui/$(id -u)" "$PLIST" 2>/dev/null || launchctl load "$PLIST" 2>/dev/null || true
  launchctl enable "$LABEL" 2>/dev/null || true
  launchctl kickstart -k "$LABEL" 2>/dev/null || true
  for _ in $(seq 1 20); do
    alive && break
    sleep 0.25
  done
fi

if alive; then
  echo "本机收集服务已连接: http://127.0.0.1:8765"
  echo "保存目录: $HOME/Desktop/批量下载"
  echo "工程目录: $ROOT"
else
  echo "启动失败。日志: $HOME/Library/Logs/video-batch/err.log"
  tail -n 40 "$HOME/Library/Logs/video-batch/err.log" 2>/dev/null || true
  read -r -p "按回车关闭窗口"
  exit 1
fi

open "$ROOT/extension"
open -a "Google Chrome" "chrome://extensions/" 2>/dev/null || true
echo
echo "下一步："
echo "1. chrome://extensions 打开「开发者模式」→「加载已解压的扩展程序」→ 选本目录 extension/"
echo "2. 主题搜请先双击「启动主题Chrome.command」"
echo
read -r -p "按回车关闭窗口"
