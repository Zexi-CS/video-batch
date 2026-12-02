#!/usr/bin/env python3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OLD = """promises2.push(this._browser._session.send("Browser.setDownloadBehavior", {
            behavior: this._options.acceptDownloads === "accept" ? "allowAndName" : "deny",
            browserContextId: this._browserContextId,
            downloadPath: this._browser.options.downloadsPath,
            eventsEnabled: true
          }));"""
NEW = """promises2.push(this._browser._session.send("Browser.setDownloadBehavior", {
            behavior: this._options.acceptDownloads === "accept" ? "allowAndName" : "deny",
            browserContextId: this._browserContextId,
            downloadPath: this._browser.options.downloadsPath,
            eventsEnabled: true
          }).catch(() => {
          }));"""


def candidates():
    found = []
    venv = ROOT / ".venv"
    if venv.is_dir():
        found.extend(venv.glob("lib/python*/site-packages/playwright/driver/package/lib/coreBundle.js"))
    pydeps = ROOT / ".pydeps" / "playwright" / "driver" / "package" / "lib" / "coreBundle.js"
    if pydeps.is_file():
        found.append(pydeps)
    return found


def patch_one(path: Path) -> str:
    text = path.read_text(encoding="utf-8")
    if "Browser.setDownloadBehavior" not in text:
        return f"skip missing mark: {path}"
    idx = text.find("Browser.setDownloadBehavior")
    window = text[idx: idx + 500]
    if ".catch(() =>" in window:
        return f"already patched: {path}"
    if OLD not in text:
        return f"skip pattern changed: {path}"
    path.write_text(text.replace(OLD, NEW, 1), encoding="utf-8")
    return f"patched: {path}"


def main():
    paths = candidates()
    if not paths:
        print("no coreBundle.js found")
        return 0
    for path in paths:
        print(patch_one(path))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
