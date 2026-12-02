# video-batch

本机批量收集 / 下载多平台作品（macOS + Chrome）。

- **方式 A**：Chrome 扩展在当前页面收集链接 → 本机服务下载到桌面「批量下载」
- **方式 B**：主题词后台搜索（L2：B站/YouTube；L1：挂本机 Chrome 调试口，与扩展同会话）

> 本工具只在你自己电脑上跑，不经过第三方云；各平台登录态也只存在于你的浏览器。

## 一键安装

1. 安装 [Homebrew](https://brew.sh)（如尚未安装）
2. 下载或 `git clone` 本仓库
3. 双击 **`一键安装.command`**
4. Chrome 打开 `chrome://extensions` → 开启「开发者模式」→「加载已解压的扩展程序」→ 选择仓库里的 `extension/`

## 日常使用

| 操作 | 文件 |
|---|---|
| 启动收集服务 + 打开扩展目录 | `启动收集.command` |
| 主题搜（方式 B）前先开调试口 Chrome | `启动主题Chrome.command` |
| 命令行主题搜 | `主题下载.command "关键词" --enqueue` |
| 按 `链接.txt` 批量下 | `开始下载.command` |

保存目录默认：`~/Desktop/批量下载`

## 平台说明（简要）

- 扩展收集：B站 / YouTube / 抖音 / 快手 / 小红书 / TikTok / X / Instagram / Facebook 等
- 主题搜 L2：B站、YouTube
- 主题搜 L1：抖音、快手、小红书、TikTok、X、Instagram、Facebook…（与本机 Chrome 登录态一致）
- 微博：主题搜跳过

## 依赖

- macOS + Google Chrome
- Homebrew：`ffmpeg`、`yt-dlp`、`gallery-dl`（可选 `lux`）
- Python 3 + `playwright`（装在仓库 `.pydeps/`，不污染系统）

## 开发

```bash
python3 -m pip install -r requirements.txt -t .pydeps
PYTHONPATH=.pydeps python3 -m playwright install chromium
bash 启动收集.command
```

## License

MIT
