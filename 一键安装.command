#!/bin/bash
set -e
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin"
ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

echo "=========================================="
echo " video-batch 一键安装（macOS + Chrome）"
echo "=========================================="
echo "目录: $ROOT"
echo

if ! command -v brew >/dev/null 2>&1; then
  echo "未检测到 Homebrew。请先安装: https://brew.sh"
  read -r -p "按回车关闭窗口"
  exit 1
fi

if ! command -v python3 >/dev/null 2>&1; then
  echo "正在安装 python3…"
  brew install python
fi

echo ">>> 安装下载工具（ffmpeg / yt-dlp / gallery-dl / lux）"
brew list ffmpeg >/dev/null 2>&1 || brew install ffmpeg
brew list yt-dlp >/dev/null 2>&1 || brew install yt-dlp
brew list gallery-dl >/dev/null 2>&1 || brew install gallery-dl
brew list lux >/dev/null 2>&1 || brew install lux || echo "（lux 可选，安装失败可忽略）"

echo ">>> 创建虚拟环境 .venv 并安装 Python 依赖"
if [ ! -x "$ROOT/.venv/bin/python3" ]; then
  python3 -m venv "$ROOT/.venv"
fi
"$ROOT/.venv/bin/python3" -m pip install --upgrade pip
"$ROOT/.venv/bin/python3" -m pip install -r requirements.txt
PY="$ROOT/.venv/bin/python3"

echo ">>> 安装 Playwright Chromium（主题搜 L1 用）"
export PLAYWRIGHT_BROWSERS_PATH="${PLAYWRIGHT_BROWSERS_PATH:-$HOME/Library/Caches/ms-playwright}"
"$PY" -m playwright install chromium
"$PY" "$ROOT/scripts/patch_playwright_cdp.py" || true

chmod +x \
  "一键安装.command" \
  "启动收集.command" \
  "启动主题Chrome.command" \
  "主题下载.command" \
  "开始下载.command" \
  "run_collect_service.sh" \
  "scripts/python.sh" \
  "scripts/patch_playwright_cdp.py" 2>/dev/null || true

mkdir -p "$HOME/Desktop/批量下载"

echo ">>> 注册并启动本机收集服务"
LABEL="gui/$(id -u)/com.video-batch.collect"
PLIST="$HOME/Library/LaunchAgents/com.video-batch.collect.plist"
WRAPPER="$HOME/Library/Application Support/video-batch/run_collect_service.sh"
mkdir -p "$HOME/Library/Application Support/video-batch" "$HOME/Library/Logs/video-batch"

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

launchctl bootout "$LABEL" 2>/dev/null || true
launchctl bootstrap "gui/$(id -u)" "$PLIST" 2>/dev/null || launchctl load "$PLIST" 2>/dev/null || true
launchctl enable "$LABEL" 2>/dev/null || true
launchctl kickstart -k "$LABEL" 2>/dev/null || true

ok=0
for _ in $(seq 1 40); do
  if curl -sf --max-time 1 "http://127.0.0.1:8765/api/health" >/dev/null; then
    ok=1
    break
  fi
  sleep 0.25
done

# 健康检查：确认 cryptography / greenvideo_client 可导入
if [ "$ok" = 1 ]; then
  if ! curl -sf --max-time 2 "http://127.0.0.1:8765/api/health" | "$PY" -c 'import sys,json; d=json.load(sys.stdin); assert d.get("ok") is True; print("health_ok")'; then
    ok=0
    echo "健康检查 JSON 异常，请看日志"
  fi
fi

echo
if [ "$ok" = 1 ]; then
  echo "安装完成。收集服务已启动: http://127.0.0.1:8765"
else
  echo "依赖已装好，但服务未起来。可双击「启动收集.command」重试。"
  echo "日志: $HOME/Library/Logs/video-batch/err.log"
  tail -n 30 "$HOME/Library/Logs/video-batch/err.log" 2>/dev/null || true
fi

echo
echo "还差手动一步（Chrome 限制，脚本无法代替）："
echo "1. 打开 Chrome → chrome://extensions → 开发者模式 → 加载已解压的扩展程序"
echo "   选择文件夹: $ROOT/extension"
echo "2. 要用主题搜（方式 B）时，双击「启动主题Chrome.command」"
echo
open "$ROOT/extension" 2>/dev/null || true
open -a "Google Chrome" "chrome://extensions/" 2>/dev/null || true
read -r -p "按回车关闭窗口"
