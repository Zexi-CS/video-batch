#!/usr/bin/env python3
import json
import os
import re
import time
import urllib.parse
import urllib.request
from pathlib import Path

import work_links

PROFILE_DIR = Path.home() / "Desktop" / "批量下载" / ".browser-profile"
CDP_ENDPOINT = os.environ.get("THEME_CDP", "http://127.0.0.1:9222")

L1_SEARCH_URLS = {
    "抖音": "https://www.douyin.com/search/{q}?type=video",
    "快手": "https://www.kuaishou.com/search/video?searchKey={q}",
    "小红书": "https://www.xiaohongshu.com/search_result?keyword={q}&source=web_search_result_notes",
    "TikTok": "https://www.tiktok.com/search?lang=zh-Hans&q={q}",
    "X": "https://x.com/search?q={q}&src=typed_query&f=media",
    "Instagram": "https://www.instagram.com/explore/search/keyword/?q={q}",
    "Facebook": "https://www.facebook.com/watch/search/?q={q}",
    "B站": "https://search.bilibili.com/video?keyword={q}",
    "YouTube": "https://www.youtube.com/results?search_query={q}",
}

# 备选页：小红书国际站；快手搜页未登录常空，改走公开精彩页再按主题词筛
L1_SEARCH_URLS_FALLBACK = {
    "小红书": "https://www.rednote.com/search_result?keyword={q}",
    "快手": "https://www.kuaishou.com/brilliant",
}

GATHER_JS = r"""
() => {
  const found = [];
  const seen = new Set();
  const push = (url, title, thumb) => {
    if (!url || seen.has(url)) return;
    seen.add(url);
    found.push({
      url: String(url),
      title: String(title || "").replace(/\s+/g, " ").trim().slice(0, 160),
      thumb: String(thumb || "").slice(0, 800),
    });
  };
  const html = document.documentElement ? document.documentElement.innerHTML : "";
  const host = location.hostname;

  document.querySelectorAll("a[href]").forEach((a) => {
    const href = a.href || "";
    if (!href.startsWith("http")) return;
    const text = (a.innerText || a.getAttribute("aria-label") || "").replace(/\s+/g, " ").trim();
    const img = a.querySelector("img");
    const thumb = img ? (img.currentSrc || img.src || "") : "";
    if (
      /\/video\/|\/short-video\/|\/explore\/|\/discovery\/item\/|\/status\/|\/reel\/|\/reels\/|\/p\/|watch\?v=|\/videos\/|fb\.watch|\/photo\//.test(href)
    ) {
      push(href, text, thumb);
    }
  });

  if (host.includes("douyin.com")) {
    [...html.matchAll(/(?:aweme_id|awemeId|modal_id|group_id)[^0-9]{0,12}(\d{15,20})/g)].forEach((m) => {
      push("https://www.douyin.com/video/" + m[1], "", "");
    });
  }
  if (host.includes("kuaishou.com")) {
    [...html.matchAll(/\/short-video\/([0-9A-Za-z_-]{4,})/g)].forEach((m) => {
      push("https://www.kuaishou.com/short-video/" + m[1], "", "");
    });
    [...html.matchAll(/"photoId"\s*:\s*"([0-9A-Za-z_-]{4,})"/g)].forEach((m) => {
      push("https://www.kuaishou.com/short-video/" + m[1], "", "");
    });
  }
  if (host.includes("xiaohongshu.com") || host.includes("rednote.com")) {
    [...html.matchAll(/\/(?:explore|discovery\/item)\/([0-9a-f]{16,})/gi)].forEach((m) => {
      push("https://www.xiaohongshu.com/explore/" + m[1], "", "");
    });
  }
  if (host.includes("bilibili.com")) {
    [...html.matchAll(/\/video\/(BV[0-9A-Za-z]{10})/g)].forEach((m) => {
      push("https://www.bilibili.com/video/" + m[1], "", "");
    });
  }
  if (host.includes("youtube.com")) {
    [...html.matchAll(/[?&]v=([\w-]{11})/g)].forEach((m) => {
      push("https://www.youtube.com/watch?v=" + m[1], "", "");
    });
  }
  if (host.includes("tiktok.com")) {
    [...html.matchAll(/https?:\/\/www\.tiktok\.com\/@[^"'\\\s]+\/video\/\d+/g)].forEach((m) => {
      push(m[0], "", "");
    });
  }
  if (host.includes("x.com") || host.includes("twitter.com")) {
    [...html.matchAll(/https?:\/\/(?:x|twitter)\.com\/[^/'"]+\/status\/\d+/g)].forEach((m) => {
      push(m[0].replace("twitter.com", "x.com"), "", "");
    });
  }
  if (host.includes("instagram.com")) {
    [...html.matchAll(/\/(p|reel|reels)\/([A-Za-z0-9_-]+)/g)].forEach((m) => {
      const k = String(m[1]).indexOf("reel") === 0 ? "reel" : m[1];
      push("https://www.instagram.com/" + k + "/" + m[2], "", "");
    });
  }
  return found.slice(0, 120);
}
"""


def _query(theme):
    terms = work_links.theme_terms(theme)
    return " ".join(terms) if terms else str(theme or "").strip()


def profile_dir():
    path = Path(os.environ.get("THEME_BROWSER_PROFILE", "") or PROFILE_DIR).expanduser()
    path.mkdir(parents=True, exist_ok=True)
    return path


def cdp_ready(endpoint=None):
    endpoint = (endpoint or CDP_ENDPOINT).rstrip("/")
    try:
        with urllib.request.urlopen(endpoint + "/json/version", timeout=2) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return bool(data.get("webSocketDebuggerUrl")), data
    except Exception as exc:
        return False, {"error": str(exc)}


def _playwright_env():
    os.environ.setdefault(
        "PLAYWRIGHT_BROWSERS_PATH",
        str(Path.home() / "Library" / "Caches" / "ms-playwright"),
    )


def connect_chrome():
    """挂接本机已开调试口的 Chrome（与方式 A 同一会话）。"""
    from playwright.sync_api import sync_playwright

    _playwright_env()
    ok, info = cdp_ready()
    if not ok:
        raise RuntimeError(
            "本机 Chrome 调试口未开。请先双击「启动主题Chrome.command」"
            f"（CDP={CDP_ENDPOINT}；详情: {info}）"
        )
    last_exc = None
    for _ in range(3):
        pw = sync_playwright().start()
        try:
            browser = pw.chromium.connect_over_cdp(CDP_ENDPOINT)
            context = browser.contexts[0] if browser.contexts else browser.new_context()
            return pw, browser, context, "cdp"
        except Exception as exc:
            last_exc = exc
            try:
                pw.stop()
            except Exception:
                pass
            time.sleep(0.6)
    raise RuntimeError(f"挂接 Chrome CDP 失败: {last_exc}")


def _harvest_api_payloads(payloads, platform):
    found = []
    seen = set()

    def walk(node):
        if isinstance(node, dict):
            aweme_id = str(node.get("aweme_id") or node.get("awemeId") or "")
            if platform == "抖音" and re.fullmatch(r"\d{15,20}", aweme_id):
                title = ""
                desc = node.get("desc") or node.get("title") or ""
                if isinstance(desc, str):
                    title = desc
                url = f"https://www.douyin.com/video/{aweme_id}"
                if url not in seen:
                    seen.add(url)
                    found.append({"url": url, "title": title, "thumb": ""})
            note_id = str(node.get("note_id") or node.get("id") or "")
            if platform == "小红书" and re.fullmatch(r"[0-9a-f]{16,}", note_id, re.I):
                url = f"https://www.xiaohongshu.com/explore/{note_id}"
                title = str(node.get("display_title") or node.get("title") or "")
                if url not in seen:
                    seen.add(url)
                    found.append({"url": url, "title": title, "thumb": ""})
            photo = str(node.get("photoId") or node.get("photo_id") or "")
            if platform == "快手" and re.fullmatch(r"[0-9A-Za-z_-]{4,}", photo):
                url = f"https://www.kuaishou.com/short-video/{photo}"
                title = str(node.get("caption") or node.get("title") or "")
                if url not in seen:
                    seen.add(url)
                    found.append({"url": url, "title": title, "thumb": ""})
            bvid = str(node.get("bvid") or "")
            if platform == "B站" and re.fullmatch(r"BV[0-9A-Za-z]{10}", bvid):
                url = f"https://www.bilibili.com/video/{bvid}"
                title = str(node.get("title") or "")
                if url not in seen:
                    seen.add(url)
                    found.append({"url": url, "title": title, "thumb": ""})
            for value in node.values():
                walk(value)
        elif isinstance(node, list):
            for value in node:
                walk(value)

    for payload in payloads:
        walk(payload)
    return found


def _dedupe_key(canonical, platform):
    if platform == "小红书":
        m = re.search(r"/explore/([0-9a-f]{16,})", canonical, re.I)
        if m:
            return "xhs:" + m.group(1).lower()
    return canonical


def _items_from_raw(raw_items, platform, theme, limit):
    items = []
    seen = set()
    by_key = {}
    terms = work_links.theme_terms(theme)
    for raw in raw_items:
        canonical = work_links.normalize_work_url(str((raw or {}).get("url") or ""))
        if not canonical:
            continue
        plat = work_links.platform_of(canonical)
        if plat != platform:
            continue
        key = _dedupe_key(canonical, platform)
        title = str((raw or {}).get("title") or "").strip()
        thumb = str((raw or {}).get("thumb") or "")
        if not thumb.startswith("https://"):
            thumb = ""
        picked, matched = work_links.pick_title([title], terms)
        item = {
            "url": canonical,
            "title": picked or title or "未命名作品",
            "thumb": thumb[:800],
            "platform": plat,
            "kind": work_links.kind_of(canonical),
            "match": matched if terms else True,
            "layer": "L1",
            "source": "chrome-cdp-search",
        }
        prev = by_key.get(key)
        # 小红书优先保留带 xsec_token 的链接
        if prev and platform == "小红书":
            if "xsec_token=" in prev["url"] and "xsec_token=" not in canonical:
                continue
        if key not in seen:
            seen.add(key)
            items.append(item)
            by_key[key] = item
        else:
            idx = next(i for i, it in enumerate(items) if _dedupe_key(it["url"], platform) == key)
            items[idx] = item
            by_key[key] = item
        if len(items) >= limit:
            break
    return items


DISMISS_LOGIN_JS = r"""
() => {
  const clicked = [];
  const tryClick = (el, why) => {
    if (!el) return false;
    try { el.click(); clicked.push(why); return true; } catch (e) { return false; }
  };
  const sels = [
    'button[aria-label*="关闭"]', 'button[aria-label*="Close"]', 'button[aria-label*="close"]',
    '[class*="close-button"]', '[class*="closeButton"]', '[class*="CloseButton"]',
    '[class*="modal"] [class*="close"]', '[class*="login"] [class*="close"]',
    'div[role="dialog"] button', 'div[role="dialog"] [aria-label*="关闭"]',
  ];
  for (const s of sels) {
    document.querySelectorAll(s).forEach((el, i) => tryClick(el, s + "#" + i));
  }
  [...document.querySelectorAll("button,div[role='button'],span,a,i")].forEach((el) => {
    const t = (el.innerText || el.getAttribute("aria-label") || "").replace(/\s+/g, " ").trim();
    if (!t || t.length > 12) return;
    if (
      ["关闭", "跳过", "暂不登录", "以后再说", "先不了", "Not now", "Close", "Skip", "Cancel"].includes(t)
      || t === "×" || t === "✕" || t === "x"
    ) {
      tryClick(el, "text:" + t);
    }
  });
  return clicked.slice(0, 20);
}
"""


def _hard_login_redirect(page):
    """整页跳到登录/引导才算硬墙；可关掉的弹窗不算。"""
    try:
        url = (page.url or "").lower()
    except Exception:
        return False
    return any(mark in url for mark in (
        "/login", "/onboarding", "passport", "redirect_after_login", "/i/flow/login",
    ))


def _dismiss_login_modals(page):
    for _ in range(4):
        try:
            page.evaluate(DISMISS_LOGIN_JS)
        except Exception:
            pass
        try:
            page.keyboard.press("Escape")
        except Exception:
            pass
        page.wait_for_timeout(500)


def _search_on_page(context, platform, theme, limit, wait_ms, start_url):
    api_payloads = []
    page = context.new_page()

    def on_response(response):
        try:
            req_url = response.url or ""
            if response.status != 200:
                return
            if not any(mark in req_url for mark in (
                "search", "aweme", "note", "graphql", "general", "web/search",
                "x/web-interface/search", "SearchTimeline",
            )):
                return
            if any(req_url.endswith(ext) for ext in (".css", ".js", ".woff", ".woff2", ".png", ".jpg", ".svg")):
                return
            ctype = (response.headers or {}).get("content-type", "")
            if "json" not in ctype:
                return
            text = response.text()
            if not text or len(text) > 4_000_000:
                return
            data = json.loads(text)
            api_payloads.append(data)
        except Exception:
            return

    try:
        page.on("response", on_response)
        page.goto(start_url, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(max(1500, int(wait_ms) // 2))
        _dismiss_login_modals(page)
        page.wait_for_timeout(max(1500, int(wait_ms) // 2))
        try:
            for _ in range(3):
                page.mouse.wheel(0, 2800)
                page.wait_for_timeout(900)
                _dismiss_login_modals(page)
        except Exception:
            pass
        raw_items = page.evaluate(GATHER_JS) or []
        raw_items = list(raw_items) + _harvest_api_payloads(api_payloads, platform)
        items = _items_from_raw(raw_items, platform, theme, limit)
        if not items and _hard_login_redirect(page):
            return [], "__LOGIN_WALL__"
        return items, ""
    finally:
        try:
            page.close()
        except Exception:
            pass


def search_platform(platform, theme, limit=20, headed=False, wait_ms=4500, shared=None):
    template = L1_SEARCH_URLS.get(platform)
    if not template:
        return [], f"L1 不支持 {platform}"
    query = _query(theme)
    if not query:
        return [], "主题为空"
    limit = max(1, min(int(limit or 20), 50))
    url = template.format(q=urllib.parse.quote(query))

    own = shared is None
    pw = browser = context = mode = None
    try:
        if shared:
            context = shared["context"]
            mode = shared.get("mode", "cdp")
        else:
            pw, browser, context, mode = connect_chrome()
        items, wall = _search_on_page(context, platform, theme, limit, wait_ms, url)
        if not items and platform in L1_SEARCH_URLS_FALLBACK:
            alt = L1_SEARCH_URLS_FALLBACK[platform].format(q=urllib.parse.quote(query))
            items, wall2 = _search_on_page(context, platform, theme, limit, wait_ms, alt)
            if wall2:
                wall = wall2
        if items:
            detail = ""
        elif wall == "__LOGIN_WALL__":
            detail = (
                f"L1/CDP：{platform} 当前主题 Chrome 未登录（或搜页要登录）。"
                "请在已开调试口的 Chrome 里登录该站；方式 A 扩展与方式 B 共用这一会话。"
            )
        else:
            detail = (
                f"L1/CDP 未从 {platform} 搜到可规范化作品链接"
                "（确认本机 Chrome 已打开该站且页面有内容）"
            )
        for item in items:
            item["source"] = f"chrome-{mode}-search"
        return items, detail
    except Exception as exc:
        return [], f"L1 打开失败: {exc}"
    finally:
        if own:
            try:
                if browser:
                    browser.close()
            except Exception:
                pass
            try:
                if pw:
                    pw.stop()
            except Exception:
                pass


def search_many(platforms, theme, limit_each=20, headed=False):
    results = []
    reports = []
    pw = browser = context = None
    shared = None
    try:
        pw, browser, context, mode = connect_chrome()
        shared = {"context": context, "mode": mode}
        for platform in platforms:
            items, detail = search_platform(
                platform, theme, limit_each, headed=headed, shared=shared,
            )
            results.extend(items)
            reports.append({
                "platform": platform,
                "layer": "L1",
                "count": len(items),
                "detail": detail,
                "mode": mode,
            })
    except Exception as exc:
        for platform in platforms:
            reports.append({
                "platform": platform,
                "layer": "L1",
                "count": 0,
                "detail": str(exc),
                "mode": "cdp",
            })
    finally:
        try:
            if browser:
                browser.close()
        except Exception:
            pass
        try:
            if pw:
                pw.stop()
        except Exception:
            pass
    return results, reports


def open_login(platform="抖音", wait_sec=600):
    # CDP 模式下直接在你的 Chrome 打开对应搜索页，自行登录即可
    template = L1_SEARCH_URLS.get(platform) or L1_SEARCH_URLS["抖音"]
    url = template.format(q=urllib.parse.quote("猫咪"))
    try:
        pw, browser, context, mode = connect_chrome()
    except Exception as exc:
        print(f"无法挂接 Chrome: {exc}", flush=True)
        print("请先运行「启动主题Chrome.command」", flush=True)
        return False
    page = context.new_page()
    page.goto(url, wait_until="domcontentloaded", timeout=60000)
    print(f"已在本机 Chrome（{mode}）打开：{platform}", flush=True)
    print("请在该标签页登录；完成后按回车继续…", flush=True)
    try:
        input()
    except EOFError:
        page.wait_for_timeout(min(int(wait_sec), 120) * 1000)
    try:
        page.close()
    except Exception:
        pass
    try:
        browser.close()
    except Exception:
        pass
    try:
        pw.stop()
    except Exception:
        pass
    return True


def self_check():
    assert "抖音" in L1_SEARCH_URLS
    assert "快手" in L1_SEARCH_URLS
    assert "{q}" in L1_SEARCH_URLS["抖音"]
    assert "aweme_id" in GATHER_JS
    assert CDP_ENDPOINT.startswith("http")


if __name__ == "__main__":
    self_check()
    ready, info = cdp_ready()
    print(json.dumps({
        "platforms": list(L1_SEARCH_URLS),
        "cdp": CDP_ENDPOINT,
        "cdp_ready": ready,
        "cdp_info": info,
    }, ensure_ascii=False, indent=2))
