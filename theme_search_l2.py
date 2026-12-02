#!/usr/bin/env python3
import json
import os
import shutil
import subprocess

import work_links

L2_PLATFORMS = {
    "YouTube": "ytsearch{limit}:{query}",
    "B站": "bilisearch{limit}:{query}",
}


def _yt_dlp():
    bundled = os.path.join(os.path.dirname(__file__), ".venv", "bin", "yt-dlp")
    if os.path.isfile(bundled):
        return bundled
    return shutil.which("yt-dlp") or "yt-dlp"


def _clean_env():
    env = os.environ.copy()
    for key in (
        "HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY",
        "http_proxy", "https_proxy", "all_proxy",
        "NO_PROXY", "no_proxy",
    ):
        env.pop(key, None)
    return env


def search_platform(platform, theme, limit=20):
    template = L2_PLATFORMS.get(platform)
    if not template:
        return [], f"L2 不支持 {platform}"
    query = " ".join(work_links.theme_terms(theme) or [str(theme or "").strip()])
    if not query:
        return [], "主题为空"
    limit = max(1, min(int(limit or 20), 50))
    target = template.format(limit=limit, query=query)
    cmd = [
        _yt_dlp(),
        "--flat-playlist",
        "--ignore-errors",
        "--no-warnings",
        "--dump-json",
        target,
    ]
    try:
        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=90,
            env=_clean_env(),
        )
    except Exception as exc:
        return [], f"yt-dlp 失败: {exc}"
    items = []
    seen = set()
    for line in (proc.stdout or "").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            data = json.loads(line)
        except Exception:
            continue
        url = (
            data.get("webpage_url")
            or data.get("url")
            or data.get("original_url")
            or ""
        )
        if url and not str(url).startswith("http"):
            if platform == "B站" and str(url).startswith("BV"):
                url = f"https://www.bilibili.com/video/{url}"
            elif platform == "B站" and str(data.get("id") or "").isdigit():
                url = f"https://www.bilibili.com/video/av{data.get('id')}"
            elif platform == "YouTube" and data.get("id"):
                url = f"https://www.youtube.com/watch?v={data.get('id')}"
        if platform == "B站" and url.startswith("http://"):
            url = "https://" + url[len("http://"):]
        canonical = work_links.normalize_work_url(str(url))
        if not canonical or canonical in seen:
            continue
        seen.add(canonical)
        title = str(data.get("title") or "").strip() or "未命名作品"
        thumb = ""
        thumbs = data.get("thumbnails") or []
        if isinstance(thumbs, list) and thumbs:
            thumb = str((thumbs[-1] or {}).get("url") or "")
        if not thumb.startswith("https://"):
            thumb = ""
        items.append({
            "url": canonical,
            "title": title[:160],
            "thumb": thumb[:800],
            "platform": work_links.platform_of(canonical),
            "kind": work_links.kind_of(canonical),
            "match": True,
            "layer": "L2",
            "source": "yt-dlp-search",
        })
        if len(items) >= limit:
            break
    detail = ""
    if not items:
        err = (proc.stderr or "").strip() or (proc.stdout or "").strip()
        detail = err[:300] or f"L2 未搜到结果 exit={proc.returncode}"
    return items, detail


def search_many(platforms, theme, limit_each=20):
    results = []
    reports = []
    for platform in platforms:
        items, detail = search_platform(platform, theme, limit_each)
        results.extend(items)
        reports.append({
            "platform": platform,
            "layer": "L2",
            "count": len(items),
            "detail": detail,
        })
    return results, reports


def self_check():
    assert "YouTube" in L2_PLATFORMS
    assert "B站" in L2_PLATFORMS
    assert "{limit}" in L2_PLATFORMS["YouTube"]
    sample = work_links.normalize_work_url("http://www.bilibili.com/video/av117695257254247")
    assert sample and sample.startswith("https://www.bilibili.com/video/")


if __name__ == "__main__":
    self_check()
    theme = "cats"
    items, reports = search_many(["YouTube", "B站"], theme, 2)
    print(json.dumps({"theme": theme, "items": items, "reports": reports}, ensure_ascii=False, indent=2))
