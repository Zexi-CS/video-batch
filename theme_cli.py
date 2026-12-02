#!/usr/bin/env python3
import argparse
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
PYDEPS = ROOT_DIR / ".pydeps"
if PYDEPS.is_dir():
    sys.path.insert(0, str(PYDEPS))

import theme_pipeline
import theme_search_l1


def main():
    parser = argparse.ArgumentParser(description="主题后台搜链 / 入队下载（L1+L2）")
    parser.add_argument("theme", nargs="?", help="主题词，例如：猫咪教程")
    parser.add_argument(
        "--platforms",
        default="",
        help="逗号分隔平台，空=全部。例：YouTube,B站,抖音",
    )
    parser.add_argument("--limit", type=int, default=8, help="每站条数，默认 8")
    parser.add_argument("--headed", action="store_true", help="有头浏览器（仅调试）")
    parser.add_argument("--login", metavar="PLATFORM", help="打开有头窗口登录某站，写入浏览器档案")
    parser.add_argument("--json", action="store_true", help="只输出 JSON")
    parser.add_argument("--enqueue", action="store_true", help="搜完后通过本机 8765 入队下载")
    parser.add_argument("--dry-run", action="store_true", help="入队时只演练不落盘")
    args = parser.parse_args()

    if args.login:
        theme_search_l1.open_login(args.login)
        return 0

    if not args.theme:
        parser.error("需要 theme，或使用 --login 平台名")

    platforms = [part.strip() for part in args.platforms.split(",") if part.strip()]
    payload = theme_pipeline.run_theme_search(
        args.theme,
        platforms=platforms or None,
        limit_each=args.limit,
        headed=args.headed,
    )
    root = Path.home() / "Desktop" / "批量下载"
    theme_pipeline.write_audit(root, payload)

    if args.enqueue and payload.get("ok"):
        import urllib.request

        body = json.dumps({
            "urls": [item["url"] for item in payload.get("items") or []],
            "dry_run": bool(args.dry_run),
        }).encode("utf-8")
        req = urllib.request.Request(
            "http://127.0.0.1:8765/api/jobs",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                enqueue_result = json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            enqueue_result = {"ok": False, "error": str(exc)}
        payload["enqueue_result"] = enqueue_result

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0 if payload.get("ok") else 1

    print(f"主题: {payload.get('theme')}")
    print(f"平台: {', '.join(payload.get('platforms') or [])}")
    print(f"搜到: {payload.get('count')} 条")
    for row in payload.get("reports") or []:
        print(f"- {row.get('layer')} {row.get('platform')}: {row.get('count')}  {row.get('detail') or ''}")
    for item in payload.get("items") or []:
        print(f"  [{item.get('layer')}/{item.get('platform')}] {item.get('title')}  {item.get('url')}")
    if "enqueue_result" in payload:
        print("入队:", payload["enqueue_result"])
    return 0 if payload.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
