#!/usr/bin/env python3
import json
import time
from pathlib import Path

import theme_search_l1
import theme_search_l2
import work_links

ALL_PLATFORMS = [
    "YouTube",
    "B站",
    "抖音",
    "快手",
    "小红书",
    "TikTok",
    "X",
    "Instagram",
    "Facebook",
]

# L2 能快的站优先走 yt-dlp 搜索；失败再回落 L1
L2_FIRST = {"YouTube", "B站"}
# 主题后台 L1：仅尝试「独立 Chromium」；不强制等同于 Chrome 扩展收集能力
L1_ALWAYS = {
    "抖音",
    "快手",
    "小红书",
    "TikTok",
    "X",
    "Instagram",
    "Facebook",
}
# 微博：主题流水线不再覆盖（扩展收集若页面已登录仍可用，但不进主题目标）
SKIP_THEME = {"微博"}
# 这些站在「你自己的 Chrome + 扩展」里通常已能收集；与 Playwright 空档案登录墙不是同一条能力
EXTENSION_COLLECT_OK = {
    "TikTok",
    "抖音",
    "B站",
    "YouTube",
    "快手",
    "Facebook",
    "Instagram",
    "X",
    "小红书",
}


def normalize_platforms(platforms):
    if not platforms:
        return list(ALL_PLATFORMS)
    cleaned = []
    seen = set()
    alias = {
        "youtube": "YouTube",
        "yt": "YouTube",
        "bilibili": "B站",
        "bili": "B站",
        "douyin": "抖音",
        "kuaishou": "快手",
        "xhs": "小红书",
        "rednote": "小红书",
        "xiaohongshu": "小红书",
        "tiktok": "TikTok",
        "twitter": "X",
        "x": "X",
        "instagram": "Instagram",
        "ig": "Instagram",
        "facebook": "Facebook",
        "fb": "Facebook",
        "weibo": "微博",
    }
    for raw in platforms:
        name = str(raw or "").strip()
        if not name:
            continue
        mapped = alias.get(name.casefold(), name)
        if mapped in SKIP_THEME:
            continue
        if mapped not in ALL_PLATFORMS:
            continue
        if mapped in seen:
            continue
        seen.add(mapped)
        cleaned.append(mapped)
    return cleaned or list(ALL_PLATFORMS)


def dedupe_items(items):
    seen = set()
    out = []
    for item in items or []:
        url = item.get("url")
        if not url or url in seen:
            continue
        seen.add(url)
        out.append(item)
    return out


def run_theme_search(theme, platforms=None, limit_each=12, headed=False, prefer_match=True):
    theme = str(theme or "").strip()
    if not theme:
        return {
            "ok": False,
            "error": "主题不能为空",
            "items": [],
            "reports": [],
        }
    selected = normalize_platforms(platforms)
    limit_each = max(1, min(int(limit_each or 12), 50))
    l2_targets = [name for name in selected if name in L2_FIRST]
    l1_targets = [name for name in selected if name in L1_ALWAYS or name not in L2_FIRST]

    items = []
    reports = []

    if l2_targets:
        got, rep = theme_search_l2.search_many(l2_targets, theme, limit_each)
        items.extend(got)
        reports.extend(rep)
        # L2 空结果的站回落到 L1
        for row in rep:
            if row.get("count", 0) == 0 and row.get("platform") in selected:
                if row["platform"] not in l1_targets:
                    l1_targets.append(row["platform"])

    if l1_targets:
        got, rep = theme_search_l1.search_many(
            l1_targets,
            theme,
            limit_each,
            headed=headed,
        )
        items.extend(got)
        reports.extend(rep)

    items = dedupe_items(items)
    if prefer_match and work_links.theme_terms(theme):
        matched = [item for item in items if item.get("match")]
        if matched:
            items = matched

    return {
        "ok": True,
        "theme": theme,
        "platforms": selected,
        "limit_each": limit_each,
        "count": len(items),
        "items": items,
        "reports": reports,
        "ts": int(time.time()),
    }


def write_audit(root, payload):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    path = root / "theme_audit.jsonl"
    slim = {
        "ts": payload.get("ts"),
        "theme": payload.get("theme"),
        "platforms": payload.get("platforms"),
        "count": payload.get("count"),
        "reports": payload.get("reports"),
        "sample": [item.get("url") for item in (payload.get("items") or [])[:8]],
    }
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(slim, ensure_ascii=False) + "\n")
    return path


def self_check():
    assert normalize_platforms(["yt", "抖音", "douyin"]) == ["YouTube", "抖音"]
    assert "YouTube" in L2_FIRST
    assert "抖音" in L1_ALWAYS
    theme_search_l2.self_check()
    theme_search_l1.self_check()


if __name__ == "__main__":
    self_check()
    print("theme_pipeline self_check ok")
