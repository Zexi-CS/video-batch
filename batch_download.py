#!/usr/bin/env python3
import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

import work_links

UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
)
URL_RE = re.compile(r"https?://[A-Za-z0-9._~:/?#\[\]@!$&'()*+,;=%-]+")
BARE_RE = re.compile(
    r"(?<![\w/])((?:v\.douyin\.com|iesdouyin\.com|xhslink\.com|xhs\.cn|"
    r"v\.kuaishou\.com|b23\.tv)/[A-Za-z0-9._~:/?#@!$&'()*+,;=%-]+)"
)
SKIP_MARKS = (
    "has already been recorded in the archive",
    "has already been downloaded",
)
COOKIE_MARKS = (
    "fresh cookies",
    "cookies (not necessarily",
    "login required",
    "sign in to confirm",
    "请登录",
    "需要登录",
    "验证码",
    "captcha",
)
PROFILE_MARKS = (
    "space.bilibili.com",
    "xiaohongshu.com/user/profile",
    "douyin.com/user/",
    "kuaishou.com/profile/",
    "weibo.com/u/",
    "weibo.com/n/",
)
SHORT_MARKS = (
    "v.douyin.com",
    "iesdouyin.com",
    "xhslink.com",
    "xhs.cn",
    "v.kuaishou.com",
    "b23.tv",
)


def brew_path():
    os.environ["PATH"] = "/opt/homebrew/bin" + os.pathsep + os.environ.get("PATH", "")


def host_of(url):
    try:
        netloc = urllib.parse.urlparse(url).netloc.lower()
    except Exception:
        return ""
    return netloc.split("@")[-1].split(":")[0]


def clean_url(url):
    return url.strip().rstrip(".,;)]>\"'")


def usable_text(text):
    kept = []
    for line in text.splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        kept.append(line)
    return "\n".join(kept)


def extract_urls(text):
    source = usable_text(text)
    found = [clean_url(item) for item in URL_RE.findall(source)]
    found.extend(clean_url("https://" + item) for item in BARE_RE.findall(source))
    ordered = []
    seen = set()
    for url in found:
        if not url.lower().startswith(("http://", "https://")):
            continue
        if host_of(url) == "greenvideo.cc" or host_of(url).endswith(".greenvideo.cc"):
            continue
        key = urllib.parse.urlunsplit(urllib.parse.urlsplit(url)._replace(fragment=""))
        if key in seen:
            continue
        seen.add(key)
        ordered.append(key)
    return ordered


def is_profile(url):
    value = url.lower()
    return any(mark in value for mark in PROFILE_MARKS)


def is_kuaishou(host):
    return any(mark in host for mark in ("kuaishou.com", "gifshow.com", "chenzhongtech.com"))


def is_xhs(host):
    return "xiaohongshu.com" in host or "rednote.com" in host or "xhslink.com" in host or host.endswith("xhs.cn")


def is_douyin(host):
    return "douyin.com" in host or "iesdouyin.com" in host


def is_direct_image(url):
    path = urllib.parse.urlparse(url).path.lower()
    return path.endswith((".jpg", ".jpeg", ".png", ".webp", ".gif"))


def engines_for(url):
    host = host_of(url)
    if is_kuaishou(host):
        return ["greenvideo", "lux", "yt-dlp"]
    if is_xhs(host):
        return ["greenvideo", "yt-dlp", "xhs-images", "lux"]
    if is_douyin(host):
        return ["greenvideo", "yt-dlp", "lux"]
    if is_direct_image(url):
        return ["direct"]
    if "weibo.com" in host or "weibo.cn" in host:
        return ["greenvideo", "yt-dlp", "gallery-dl"]
    if "tiktok.com" in host:
        return ["yt-dlp", "greenvideo", "gallery-dl"]
    if any(mark in host for mark in (
        "instagram.com", "twitter.com", "x.com", "facebook.com", "fb.watch",
        "tumblr.com", "pinterest.com",
    )):
        return ["yt-dlp", "greenvideo", "gallery-dl"]
    if "youtube.com" in host or host == "youtu.be":
        return ["yt-dlp", "greenvideo"]
    return ["yt-dlp", "greenvideo", "gallery-dl", "lux"]


def safe_name(name):
    text = re.sub(r"[\\/:*?\"<>|\n\r\t]", " ", name or "")
    text = re.sub(r"\s+", " ", text).strip(" .")
    return text[:60] or "未命名"


def needs_cookie(text):
    lowered = (text or "").lower()
    return any(mark in lowered for mark in COOKIE_MARKS)


def public_tail(text):
    lines = []
    for line in (text or "").splitlines():
        if "cookie" in line.lower():
            continue
        lines.append(line)
    return "\n".join(lines[-12:]).strip()


def installed_browsers():
    home = Path.home()
    checks = [
        ("chrome", home / "Library/Application Support/Google/Chrome"),
        ("edge", home / "Library/Application Support/Microsoft Edge"),
        ("brave", home / "Library/Application Support/BraveSoftware/Brave-Browser"),
        ("firefox", home / "Library/Application Support/Firefox"),
        ("safari", home / "Library/Cookies/Cookies.binarycookies"),
    ]
    return [name for name, path in checks if path.exists()]


def run_cmd(cmd, timeout):
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout,
            text=True,
            errors="replace",
        )
    except subprocess.TimeoutExpired:
        return 124, "超时"
    except FileNotFoundError:
        return 127, "找不到程序: " + cmd[0]
    return proc.returncode, proc.stdout or ""


def snapshot(root):
    files = set()
    if not root.exists():
        return files
    for path in root.rglob("*"):
        if not path.is_file():
            continue
        if path.name.startswith(".") or path.name == "记录.txt":
            continue
        if path.suffix in {".part", ".ytdl", ".temp", ".tmp"}:
            continue
        files.add(path.resolve())
    return files


def succeeded(code, output, before, after):
    new_files = after - before
    if new_files:
        # 超时留下的分片/未合并文件不算成功（例如 .f30080.mp4 + .m4a.part）
        if code == 124:
            return False
        return True
    if code == 0 and any(mark in output for mark in SKIP_MARKS):
        return True
    return False


def ytdlp_cmd(root, archive, browser, extra):
    cmd = [
        "yt-dlp",
        "--newline",
        "--no-colors",
        "--windows-filenames",
        "--merge-output-format", "mp4",
        "--retries", "3",
        "--fragment-retries", "3",
        "--continue",
        "--no-overwrites",
        "--socket-timeout", "30",
        "--download-archive", str(archive),
        "-o", str(root / "%(extractor)s" / "%(title).60s [%(id)s].%(ext)s"),
    ]
    ffmpeg = Path("/opt/homebrew/bin/ffmpeg")
    if ffmpeg.exists():
        cmd.extend(["--ffmpeg-location", str(ffmpeg)])
    if browser:
        cmd.extend(["--cookies-from-browser", browser])
    cmd.extend(extra)
    return cmd


def pick_xhs_images(thumbnails):
    rows = [item for item in thumbnails or [] if isinstance(item, dict) and item.get("url")]
    picked = []
    index = 0
    while index < len(rows):
        current = rows[index]
        nxt = rows[index + 1] if index + 1 < len(rows) else None
        same_size = (
            nxt
            and current.get("width")
            and current.get("width") == nxt.get("width")
            and current.get("height") == nxt.get("height")
        )
        picked.append(current["url"])
        index += 2 if same_size else 1
    unique = []
    seen = set()
    for url in picked:
        if any(mark in url for mark in ("/avatar/", "emoji")):
            continue
        key = urllib.parse.urlparse(url).path.rsplit("/", 1)[-1]
        if key in seen:
            continue
        seen.add(key)
        unique.append(url)
    return unique


def load_info(url, browser):
    cmd = [
        "yt-dlp", "-J", "--skip-download", "--ignore-no-formats-error",
        "--no-warnings", "--no-colors", "--socket-timeout", "30",
    ]
    if browser:
        cmd.extend(["--cookies-from-browser", browser])
    cmd.append(url)
    code, output = run_cmd(cmd, 90)
    start = output.find("{")
    if start < 0:
        return None, output
    try:
        return json.loads(output[start:]), output
    except json.JSONDecodeError:
        return None, output if code else output


def download_bytes(url, referer):
    request = urllib.request.Request(url, headers={
        "User-Agent": UA,
        "Referer": referer,
        "Accept": "image/avif,image/webp,image/*,*/*",
    })
    with urllib.request.urlopen(request, timeout=60) as response:
        data = response.read()
        ctype = response.headers.get("Content-Type", "")
    return data, ctype


def ext_of(url, ctype):
    lowered = (ctype or "").lower()
    if "png" in lowered:
        return ".png"
    if "webp" in lowered:
        return ".webp"
    if "gif" in lowered:
        return ".gif"
    if "jpeg" in lowered or "jpg" in lowered:
        return ".jpg"
    suffix = Path(urllib.parse.urlparse(url).path).suffix.lower()
    if suffix in {".jpg", ".jpeg", ".png", ".webp", ".gif"}:
        return ".jpg" if suffix == ".jpeg" else suffix
    return ".jpg"


def save_xhs_images(info, root):
    images = pick_xhs_images(info.get("thumbnails"))
    if not images:
        return False, "没有解析到图片，需要登录后再试"
    title = safe_name(info.get("title") or info.get("id") or "未命名")
    note_id = safe_name(str(info.get("id") or "note"))
    folder = root / "小红书图集" / f"{title} [{note_id}]"
    folder.mkdir(parents=True, exist_ok=True)
    referer = info.get("webpage_url") or "https://www.xiaohongshu.com/"
    saved = 0
    errors = []
    for index, url in enumerate(images, 1):
        try:
            data, ctype = download_bytes(url, referer)
        except Exception as exc:
            errors.append(str(exc))
            continue
        if len(data) < 512:
            errors.append("文件过小")
            continue
        target = folder / f"{index:02d}{ext_of(url, ctype)}"
        target.write_bytes(data)
        saved += 1
    if saved:
        return True, f"小红书图集 {saved} 张，目录 {folder}"
    return False, "图片下载失败 " + "; ".join(errors[:3])


def expand_url(url):
    host = host_of(url)
    if not any(mark in host for mark in SHORT_MARKS):
        return url
    request = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            final = response.geturl()
            ctype = response.headers.get("Content-Type", "")
            body = ""
            if "text" in ctype or "json" in ctype or not ctype:
                body = response.read(300000).decode("utf-8", "replace")
    except Exception:
        return url
    blob = final + "\n" + body
    if "douyin.com" in host or "douyin.com" in final or "iesdouyin.com" in host:
        matched = re.search(r"(?:/video/|modal_id=)(\d{15,})", blob)
        if matched:
            return f"https://www.douyin.com/video/{matched.group(1)}"
    if is_xhs(host) or "xiaohongshu.com" in final:
        if re.search(r"xiaohongshu\.com/(?:explore|discovery/item)/[0-9a-f]+", final):
            return urllib.parse.urlunsplit(urllib.parse.urlsplit(final)._replace(fragment=""))
        matched = re.search(r"xiaohongshu\.com/(?:explore|discovery/item)/([0-9a-f]{16,})", body)
        if matched:
            token = re.search(r"xsec_token=([A-Za-z0-9_=-]+)", blob)
            expanded = f"https://www.xiaohongshu.com/explore/{matched.group(1)}"
            if token:
                expanded += "?xsec_token=" + token.group(1)
            return expanded
    return final or url


def run_direct(url, root):
    folder = root / "图片"
    folder.mkdir(parents=True, exist_ok=True)
    try:
        data, ctype = download_bytes(url, url)
    except Exception as exc:
        return False, str(exc)
    name = safe_name(Path(urllib.parse.urlparse(url).path).stem) + ext_of(url, ctype)
    (folder / name).write_bytes(data)
    return True, "图片 1 张"


def run_engine(engine, url, root, archive, browser):
    before = snapshot(root)
    if engine == "yt-dlp":
        # B 站长视频音视频分离再合并，3 分钟经常不够
        code, output = run_cmd(ytdlp_cmd(root, archive, browser, [url]), 900)
        ok = succeeded(code, output, before, snapshot(root))
        detail = public_tail(output)
        if code == 124:
            detail = "超时，未下完（可点下载续传）" if not ok else "文件已保存（下载进程超时退出）"
        return ok, "yt-dlp", detail
    if engine == "gallery-dl":
        cmd = ["gallery-dl", "-d", str(root / "图集"), "--windows-filenames"]
        if browser:
            cmd.extend(["--cookies-from-browser", browser])
        cmd.append(url)
        code, output = run_cmd(cmd, 600)
        ok = succeeded(code, output, before, snapshot(root))
        detail = public_tail(output)
        if code == 124:
            detail = "超时，未下完（可点下载续传）" if not ok else "文件已保存（下载进程超时退出）"
        return ok, "gallery-dl", detail
    if engine == "lux":
        code, output = run_cmd(["lux", "-o", str(root / "lux"), url], 600)
        ok = succeeded(code, output, before, snapshot(root))
        detail = public_tail(output)
        if code == 124:
            detail = "超时，未下完（可点下载续传）" if not ok else "文件已保存（下载进程超时退出）"
        return ok, "lux", detail
    if engine == "xhs-images":
        info, output = load_info(url, browser)
        if not info:
            return False, "xhs-images", public_tail(output)
        formats = info.get("formats") or []
        if info.get("_type") == "playlist" or formats:
            return False, "xhs-images", "这条有视频，不按图集保存"
        ok, detail = save_xhs_images(info, root)
        return ok, "xhs-images", detail
    if engine == "direct":
        ok, detail = run_direct(url, root)
        return ok, "direct", detail
    if engine == "greenvideo":
        import greenvideo_client
        status = greenvideo_client.cooldown_status()
        if status["active"]:
            minutes = max(1, (status["remain_sec"] + 59) // 60)
            return False, "greenvideo", (
                f"冷却中，约 {minutes} 分钟后自动再开（第 {status['hits']} 档："
                f"{status['reason'] or '验证码/限流'}）"
            )
        try:
            ok, detail = greenvideo_client.fetch(url, root)
        except greenvideo_client.GreenVideoError as exc:
            return False, "greenvideo", str(exc)
        return ok, "greenvideo", detail
    return False, engine, "未知引擎"


def try_engines(url, root, archive, browser):
    details = []
    for engine in engines_for(url):
        ok, name, detail = run_engine(engine, url, root, archive, browser)
        if ok:
            return True, name, detail
        if detail:
            details.append(f"[{name}] {detail}")
    return False, "", "\n".join(details)


def process_url(url, root, archive, browser, allow_cookie_retry, dry_run):
    canonical = work_links.normalize_work_url(url)
    if canonical:
        url = canonical
    elif is_profile(url):
        return False, "跳过", "这是作者主页，已跳过。当前页面里的单条作品会直接收集。"
    target = url if dry_run else expand_url(url)
    if dry_run:
        return True, "预览", " -> ".join(engines_for(target))
    ok, name, detail = try_engines(target, root, archive, browser)
    if ok:
        return True, name, detail
    if allow_cookie_retry and browser is None and needs_cookie(detail):
        found = installed_browsers()
        if found:
            print(f"  平台要求登录或验证，改用本机 {found[0]} 的已有会话再试一次")
            ok, name, detail = try_engines(target, root, archive, found[0])
            if ok:
                return True, name, detail
    return False, "失败", detail


def collect_text(args, script_dir):
    chunks = []
    source = ""
    if args.stdin:
        chunks.append(sys.stdin.read())
        source = "标准输入"
    elif args.clipboard:
        chunks.append(read_clipboard())
        source = "剪贴板"
    elif args.items:
        for item in args.items:
            path = Path(item)
            if path.exists() and path.is_file():
                chunks.append(path.read_text(encoding="utf-8", errors="replace"))
                source = str(path)
            else:
                chunks.append(item)
                source = source or "命令参数"
    else:
        link_file = script_dir / "链接.txt"
        if link_file.exists():
            file_text = link_file.read_text(encoding="utf-8", errors="replace")
            if extract_urls(file_text):
                return file_text, str(link_file)
        clip = read_clipboard()
        if extract_urls(clip):
            return clip, "剪贴板"
        return file_text if link_file.exists() else "", str(link_file)
    return "\n".join(chunks), source


def read_clipboard():
    try:
        return subprocess.check_output(["pbpaste"], text=True, errors="replace")
    except Exception:
        return ""


def append_record(path, line):
    with path.open("a", encoding="utf-8") as handle:
        handle.write(line + "\n")


def run_self_test():
    sample = (
        "# https://www.bilibili.com/video/BV1xx411c7mD\n"
        "7.43 复制打开抖音https://v.douyin.com/iABC123/复制此链接，"
        "还有 http://xhslink.com/a/AbCdEf。\n"
        "https://www.bilibili.com/video/BV1xx411c7mD.\n"
        "https://v.douyin.com/iABC123/\n"
        "https://greenvideo.cc/watch?v=1\n"
    )
    urls = extract_urls(sample)
    assert urls == [
        "https://v.douyin.com/iABC123/",
        "http://xhslink.com/a/AbCdEf",
        "https://www.bilibili.com/video/BV1xx411c7mD",
    ], urls
    assert is_profile("https://www.douyin.com/user/MS4wLjABAAAA")
    assert not is_profile("https://www.douyin.com/video/1234567890123456789")
    assert engines_for("https://v.kuaishou.com/abc")[0] == "greenvideo"
    assert engines_for("https://www.xiaohongshu.com/explore/abc")[0] == "greenvideo"
    assert engines_for("https://www.douyin.com/video/1234567890123456789")[0] == "greenvideo"
    assert engines_for("https://weibo.com/tv/show/1034:1")[0] == "greenvideo"
    thumbs = [
        {"url": "https://cdn.example/a", "width": 1000, "height": 800},
        {"url": "https://cdn.example/a-pre", "width": 1000, "height": 800},
        {"url": "https://cdn.example/b", "width": 900, "height": 700},
        {"url": "https://cdn.example/b-pre", "width": 900, "height": 700},
    ]
    assert pick_xhs_images(thumbs) == ["https://cdn.example/a", "https://cdn.example/b"]
    assert pick_xhs_images([{"url": "https://cdn.example/only", "width": 10, "height": 10}]) == [
        "https://cdn.example/only"
    ]
    assert "/" not in safe_name("a/b:c")
    assert safe_name("") == "未命名"
    work_links.self_check()
    for tool in ("yt-dlp", "lux", "gallery-dl", "ffmpeg"):
        code, _output = run_cmd([tool, "-version"] if tool == "ffmpeg" else [tool, "--version"], 20)
        assert code == 0, tool
    print("自测通过")
    return 0


def build_parser():
    parser = argparse.ArgumentParser(description="把多条作品分享文案排队下载。视频和图集都保存，不经过 GreenVideo。")
    parser.add_argument("items", nargs="*", help="链接、分享文案，或 txt 文件")
    parser.add_argument("--stdin", action="store_true", help="从标准输入读取")
    parser.add_argument("--clipboard", action="store_true", help="只读剪贴板")
    parser.add_argument("--browser", choices=["chrome", "safari", "firefox", "edge", "brave"], help="使用本机浏览器里已经登录的会话")
    parser.add_argument("--output", default="", help="保存目录，默认 ~/Desktop/批量下载")
    parser.add_argument("--delay", type=float, default=1.0, help="每条之间停顿秒数")
    parser.add_argument("--dry-run", action="store_true", help="只列出将使用的下载引擎")
    parser.add_argument("--self-test", action="store_true", help="运行内置检查")
    return parser


def main():
    brew_path()
    args = build_parser().parse_args()
    if args.self_test:
        return run_self_test()
    script_dir = Path(__file__).resolve().parent
    text, source = collect_text(args, script_dir)
    urls = extract_urls(text)
    root = Path(args.output).expanduser() if args.output else Path.home() / "Desktop" / "批量下载"
    root.mkdir(parents=True, exist_ok=True)
    record = root / "记录.txt"
    archive = root / ".yt-archive.txt"
    print(f"来源: {source}")
    print(f"保存到: {root}")
    print("一条链接对应一条作品。作者主页会跳过。不打开 GreenVideo，也不填写验证码。")
    if not urls:
        print("没有发现链接。把分享文案放进同目录的「链接.txt」，或先复制再运行。")
        return 2
    print(f"共 {len(urls)} 条")
    if not args.dry_run:
        append_record(record, f"\n## {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  {len(urls)} 条")
    ok_count = 0
    bad = []
    for index, url in enumerate(urls, 1):
        print(f"[{index}/{len(urls)}] {url}")
        try:
            ok, status, detail = process_url(
                url, root, archive, args.browser, True, args.dry_run,
            )
        except Exception as exc:
            ok, status, detail = False, "失败", str(exc)
        if status == "跳过":
            print(f"  {detail}")
            if not args.dry_run:
                append_record(record, f"跳过\t{url}\t{detail}")
            continue
        if ok:
            ok_count += 1
            print(f"  {status}: {detail}")
            if not args.dry_run:
                append_record(record, f"成功\t{status}\t{url}")
        else:
            bad.append(url)
            print(f"  {status}")
            if detail:
                print("  " + detail.replace("\n", "\n  "))
            if not args.dry_run:
                append_record(record, f"失败\t{url}\t{public_tail(detail)}")
        if index < len(urls) and args.delay > 0 and not args.dry_run:
            import time
            time.sleep(args.delay)
    print(f"完成: 成功 {ok_count}，失败 {len(bad)}")
    if bad:
        print("失败链接:")
        for url in bad:
            print("  " + url)
    if os.environ.get("BATCH_OPEN") == "1" and ok_count and not args.dry_run:
        subprocess.run(["open", str(root)], check=False)
    return 0 if not bad else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\n已停止")
        sys.exit(130)
