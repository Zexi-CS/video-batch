import re
import urllib.parse


def host_of(url):
    try:
        netloc = urllib.parse.urlparse(url).netloc.lower()
    except Exception:
        return ""
    return netloc.split("@")[-1].split(":")[0]


def _rebuild(host, path, pairs):
    query = urllib.parse.urlencode(pairs, doseq=True)
    return urllib.parse.urlunsplit(("https", host, path, query, ""))


def _pairs(query):
    return urllib.parse.parse_qsl(query, keep_blank_values=True)


def normalize_work_url(url):
    if not url:
        return None
    raw = url.strip()
    if raw.startswith("//"):
        raw = "https:" + raw
    if not raw.lower().startswith(("http://", "https://")):
        return None
    parts = urllib.parse.urlsplit(raw)
    host = host_of(raw)
    if not host or host == "greenvideo.cc" or host.endswith(".greenvideo.cc"):
        return None
    bare = host[4:] if host.startswith("www.") else host
    path = parts.path or "/"
    query = _pairs(parts.query)

    if bare == "douyin.com" or bare.endswith(".douyin.com") or bare == "iesdouyin.com":
        modal = dict(query).get("modal_id", "")
        if re.fullmatch(r"\d{6,}", modal or ""):
            return f"https://www.douyin.com/video/{modal}"
        matched = re.search(r"/(?:video|note|gallery)/(\d{6,})", path)
        if matched:
            return f"https://www.douyin.com/video/{matched.group(1)}"
        if bare.startswith("v.douyin.") or "share" in path:
            return _rebuild(host, path, query)
        return None

    if "xiaohongshu.com" in bare or "rednote.com" in bare or bare.endswith("xhslink.com") or bare == "xhs.cn":
        if "/user/profile" in path:
            return None
        matched = re.search(r"/(?:explore|discovery/item)/([0-9a-f]{16,})", path, re.I)
        if matched:
            keep = [(key, value) for key, value in query if key in {"xsec_token", "xsec_source"}]
            return _rebuild("www.xiaohongshu.com", f"/explore/{matched.group(1)}", keep)
        if bare.endswith("xhslink.com") or bare == "xhs.cn":
            return _rebuild(host, path, query)
        return None

    if bare.endswith("bilibili.com") or bare == "b23.tv":
        if host == "space.bilibili.com":
            return None
        if bare == "b23.tv":
            return _rebuild(host, path, query)
        matched = re.search(r"/video/(BV[0-9A-Za-z]{10}|av\d+)", path, re.I)
        if matched:
            video_id = matched.group(1)
            if video_id.lower().startswith("bv"):
                video_id = "BV" + video_id[2:]
            keep = [(key, value) for key, value in query if key == "p"]
            return _rebuild("www.bilibili.com", f"/video/{video_id}", keep)
        matched = re.search(r"/bangumi/play/(ep\d+|ss\d+)", path, re.I)
        if matched:
            return _rebuild("www.bilibili.com", f"/bangumi/play/{matched.group(1).lower()}", [])
        return None

    if "kuaishou.com" in bare or "gifshow.com" in bare or "chenzhongtech.com" in bare:
        if "/profile/" in path or path.startswith("/search"):
            return None
        photo = dict(query).get("photoId") or dict(query).get("photo_id") or ""
        if re.fullmatch(r"[0-9A-Za-z_-]{4,}", photo or ""):
            return f"https://www.kuaishou.com/short-video/{photo}"
        matched = re.search(r"/(?:short-video|fw/photo|photo)/([0-9A-Za-z_-]{4,})", path)
        if matched:
            return f"https://www.kuaishou.com/short-video/{matched.group(1)}"
        if bare.startswith("v.kuaishou.") or path.startswith("/f/") or path.startswith("/s/"):
            return _rebuild(host, path.rstrip("/") or "/", [])
        return None

    if bare.endswith("weibo.com") or bare.endswith("weibo.cn"):
        if re.search(r"/u/\d+/?$", path) or path.startswith("/n/"):
            return None
        if "/tv/show/" in path or re.search(r"/(?:status|detail)/[A-Za-z0-9]+", path):
            return _rebuild(host, path, [])
        if re.fullmatch(r"/\d+/[A-Za-z0-9]+", path.rstrip("/")):
            return _rebuild("weibo.com", path.rstrip("/"), [])
        return None

    if bare in {"youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be"} or bare.endswith(".youtube.com"):
        if bare == "youtu.be":
            video_id = path.strip("/").split("/")[0]
            if re.fullmatch(r"[\w-]{6,}", video_id):
                return f"https://www.youtube.com/watch?v={video_id}"
            return None
        if path.startswith("/watch"):
            video_id = dict(query).get("v", "")
            if re.fullmatch(r"[\w-]{6,}", video_id):
                return f"https://www.youtube.com/watch?v={video_id}"
            return None
        matched = re.search(r"/(?:shorts|live|embed)/([\w-]{6,})", path)
        if matched:
            return f"https://www.youtube.com/watch?v={matched.group(1)}"
        return None

    if "tiktok.com" in bare:
        if "/video/" in path or "/photo/" in path or bare.startswith(("vm.tiktok.", "vt.tiktok.")):
            return _rebuild(host, path.rstrip("/") or "/", [])
        return None

    if bare in {"x.com", "twitter.com", "mobile.twitter.com"} or bare.endswith(".twitter.com"):
        matched = re.search(r"/([^/]+)/status/(\d+)", path)
        if matched:
            return f"https://x.com/{matched.group(1)}/status/{matched.group(2)}"
        return None

    if bare.endswith("instagram.com"):
        matched = re.search(r"/(p|reel|reels|tv)/([A-Za-z0-9_-]+)", path)
        if matched:
            kind = "reel" if matched.group(1).startswith("reel") else matched.group(1)
            return f"https://www.instagram.com/{kind}/{matched.group(2)}"
        return None

    if "facebook.com" in bare or bare == "fb.watch":
        if bare == "fb.watch":
            token = path.strip("/").split("/")[0]
            return f"https://fb.watch/{token}" if token and token not in {"watch", "reel", "videos"} else None
        video_id = dict(query).get("v", "")
        if path.endswith("/video.php") and re.fullmatch(r"\d+", video_id or ""):
            return f"https://www.facebook.com/video.php?v={video_id}"
        reel = re.search(r"/reel/(\d+)", path)
        if reel:
            return f"https://www.facebook.com/reel/{reel.group(1)}"
        videos = re.search(r"/videos/(\d+)", path)
        if videos:
            return f"https://www.facebook.com/videos/{videos.group(1)}"
        if path.startswith("/watch") and re.fullmatch(r"\d+", video_id or ""):
            return f"https://www.facebook.com/watch?v={video_id}"
        return None

    return None


def platform_of(url):
    host = host_of(url)
    if "bilibili.com" in host or host == "b23.tv":
        return "B站"
    if "douyin.com" in host or host == "iesdouyin.com":
        return "抖音"
    if "tiktok.com" in host:
        return "TikTok"
    if "youtube.com" in host or host == "youtu.be":
        return "YouTube"
    if "kuaishou.com" in host or "gifshow.com" in host or "chenzhongtech.com" in host:
        return "快手"
    if host in {"x.com", "twitter.com"} or host.endswith(".twitter.com"):
        return "X"
    if "instagram.com" in host:
        return "Instagram"
    if "facebook.com" in host or host == "fb.watch":
        return "Facebook"
    if "xiaohongshu.com" in host or "rednote.com" in host or "xhslink.com" in host or host.endswith("xhs.cn"):
        return "小红书"
    if "kuaishou.com" in host or "gifshow.com" in host or "chenzhongtech.com" in host:
        return "快手"
    if "weibo.com" in host or "weibo.cn" in host:
        return "微博"
    return "其他"


def kind_of(url):
    if any(mark in url for mark in (
        "bilibili.com/video/", "bilibili.com/bangumi/", "weibo.com/tv/", "/short-video/",
        "youtube.com/watch", "tiktok.com/", "facebook.com/watch", "facebook.com/reel",
    )):
        return "视频"
    if "xiaohongshu.com" in url or "rednote.com" in url:
        return "笔记"
    return "作品"


def theme_terms(theme):
    text = re.sub(r"[,，、|/]+", " ", str(theme or ""))
    return [part.strip() for part in text.split() if part.strip()]


def link_parts(link, title):
    parts = []
    cleaned = re.sub(r"\s+", " ", str(title or "")).strip()
    if cleaned:
        parts.append(cleaned[:160])
    if isinstance(link, dict):
        for extra in link.get("texts") or []:
            piece = re.sub(r"\s+", " ", str(extra)).strip()
            if piece:
                parts.append(piece[:160])
    return parts


def pick_title(parts, terms):
    usable = [part[:80] for part in parts if part]
    if not terms:
        return (usable[0] if usable else ""), True
    folded = [term.casefold() for term in terms]
    for part in usable:
        low = part.casefold()
        if any(term in low for term in folded):
            return part[:80], True
    return (usable[0] if usable else ""), False


def preview_links(links, theme=""):
    items = []
    seen = set()
    dropped = 0
    terms = theme_terms(theme)
    for link in links or []:
        if isinstance(link, str):
            raw, title, thumb = link, "", ""
        elif isinstance(link, dict):
            raw = str(link.get("url") or "")
            title = str(link.get("title") or "")
            thumb = str(link.get("thumb") or "")
        else:
            dropped += 1
            continue
        canonical = normalize_work_url(raw)
        if not canonical or canonical in seen:
            dropped += 1
            continue
        seen.add(canonical)
        picked, matched = pick_title(link_parts(link, title), terms)
        if not thumb.startswith("https://") or len(thumb) > 800:
            thumb = ""
        items.append({
            "url": canonical,
            "title": picked or "未命名作品",
            "thumb": thumb,
            "platform": platform_of(canonical),
            "kind": kind_of(canonical),
            "match": matched,
        })
    return items, dropped


def self_check():
    video = normalize_work_url(
        "https://www.douyin.com/user/MS4wLjABAAAA?modal_id=6961737553342991651&from=page"
    )
    assert video == "https://www.douyin.com/video/6961737553342991651", video
    assert normalize_work_url("https://www.douyin.com/user/MS4wLjABAAAA") is None
    note = normalize_work_url(
        "https://www.xiaohongshu.com/explore/6411cf99000000001300b6d9?xsec_token=AbC_12&xsec_source=pc_user&utm_source=x"
    )
    assert note == "https://www.xiaohongshu.com/explore/6411cf99000000001300b6d9?xsec_token=AbC_12&xsec_source=pc_user", note
    assert normalize_work_url("https://www.xiaohongshu.com/user/profile/abc") is None
    bili = normalize_work_url("https://www.bilibili.com/video/BV13x41117TL?spm_id_from=333&p=2")
    assert bili == "https://www.bilibili.com/video/BV13x41117TL?p=2", bili
    assert normalize_work_url("https://space.bilibili.com/123/video") is None
    assert normalize_work_url("https://www.bilibili.com/") is None
    kua = normalize_work_url("https://www.kuaishou.com/short-video/3xabc?cc=share")
    assert kua == "https://www.kuaishou.com/short-video/3xabc", kua
    assert normalize_work_url("https://www.kuaishou.com/profile/abc") is None
    assert normalize_work_url("https://www.kuaishou.com/search/video?searchKey=小狗") is None
    assert normalize_work_url("https://www.kuaishou.com/fw/photo/3xphoto01") == "https://www.kuaishou.com/short-video/3xphoto01"
    assert normalize_work_url("https://www.kuaishou.com/?photoId=3xphoto02") == "https://www.kuaishou.com/short-video/3xphoto02"
    weibo = normalize_work_url("https://weibo.com/1234567890/AbCdEf")
    assert weibo == "https://weibo.com/1234567890/AbCdEf", weibo
    assert normalize_work_url("https://weibo.com/u/1234567890") is None
    assert normalize_work_url("https://greenvideo.cc/watch?v=1") is None
    assert normalize_work_url("https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=abc") == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    assert normalize_work_url("https://youtu.be/dQw4w9WgXcQ") == "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    assert normalize_work_url("https://www.tiktok.com/@name/video/7106798200794926362") == "https://www.tiktok.com/@name/video/7106798200794926362"
    assert normalize_work_url("https://x.com/name/status/1234567890?s=20") == "https://x.com/name/status/1234567890"
    assert normalize_work_url("https://www.instagram.com/reel/AbCdEf123/") == "https://www.instagram.com/reel/AbCdEf123"
    assert normalize_work_url("https://www.facebook.com/watch?v=100") == "https://www.facebook.com/watch?v=100"
    items, dropped = preview_links([
        {"url": "https://www.bilibili.com/", "title": "首页"},
        {"url": "https://www.bilibili.com/video/BV13x41117TL", "title": "  英文歌  ", "thumb": "https://img.example/a.jpg"},
        {"url": "https://www.bilibili.com/video/BV13x41117TL?spm_id_from=333", "title": "重复"},
        {"url": "https://www.xiaohongshu.com/explore/6411cf99000000001300b6d9?xsec_token=AbC", "title": "蛋糕", "thumb": "http://insecure.example/a.jpg"},
        "https://v.douyin.com/iABC123/",
    ])
    assert dropped == 2, dropped
    assert [item["url"] for item in items] == [
        "https://www.bilibili.com/video/BV13x41117TL",
        "https://www.xiaohongshu.com/explore/6411cf99000000001300b6d9?xsec_token=AbC",
        "https://v.douyin.com/iABC123/",
    ], items
    assert items[0]["title"] == "英文歌"
    assert items[0]["platform"] == "B站"
    assert items[0]["kind"] == "视频"
    assert items[0]["thumb"] == "https://img.example/a.jpg"
    assert items[1]["thumb"] == ""
    assert items[1]["kind"] == "笔记"
    assert items[2]["platform"] == "抖音"
    assert all(item["match"] for item in items)
    themed, _ = preview_links([
        {
            "url": "https://www.bilibili.com/video/BV13x41117TL",
            "title": "1.2万",
            "texts": ["夏天的蛋糕教程", "1.2万"],
        },
        {
            "url": "https://www.xiaohongshu.com/explore/6411cf99000000001300b6d9?xsec_token=AbC",
            "title": "街头采访",
        },
        {"url": "https://v.douyin.com/iABC123/", "texts": ["巧克力蛋糕"]},
    ], theme="蛋糕，烘焙")
    assert [item["match"] for item in themed] == [True, False, True], themed
    assert themed[0]["title"] == "夏天的蛋糕教程"
