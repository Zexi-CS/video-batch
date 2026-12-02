#!/usr/bin/env python3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import batch_download
import work_links

ROOT = Path.home() / "Desktop" / "批量下载"
ARCHIVE = ROOT / ".yt-archive.txt"

SAMPLES = [
    ("B站", "https://www.bilibili.com/video/BV1er4y1a7jy/"),
    ("抖音", "https://www.douyin.com/video/6961737553342991651"),
    ("快手", "https://www.kuaishou.com/short-video/3x25msbsnncn8cs"),
    ("YouTube", "https://www.youtube.com/watch?v=jNQXAC9IVRw"),
    ("TikTok", "https://www.tiktok.com/@patroxofficial/video/6742501081818877190"),
    ("X", "https://twitter.com/freethenipple/status/643211948184596480"),
    ("Instagram", "https://www.instagram.com/p/BQ0eAlwhDrw/"),
    ("Facebook", "https://www.facebook.com/video.php?v=637842556329505"),
]


def main():
    batch_download.brew_path()
    ROOT.mkdir(parents=True, exist_ok=True)
    report = []
    print(f"保存到: {ROOT}")
    for name, url in SAMPLES:
        canonical = work_links.normalize_work_url(url) or url
        print(f"\n== {name} ==")
        print(canonical)
        print("引擎:", " -> ".join(batch_download.engines_for(canonical)))
        ok, status, detail = batch_download.process_url(canonical, ROOT, ARCHIVE, None, True, False)
        print("结果:", "合格" if ok else "不合格", status)
        if detail:
            print(detail[:300])
        report.append((name, ok, f"{status}: {detail[:180]}"))
    print("\n## 汇总")
    for name, ok, detail in report:
        print(("合格" if ok else "不合格"), name, detail)
    passed = sum(1 for _, ok, _ in report if ok)
    print(f"通过 {passed}/{len(report)}")
    (ROOT / "平台演示报告.txt").write_text(
        "\n".join([f"{'合格' if ok else '不合格'}\t{name}\t{detail}" for name, ok, detail in report]),
        encoding="utf-8",
    )
    return 0 if passed == len(report) else 1


if __name__ == "__main__":
    raise SystemExit(main())
