#!/usr/bin/env python3
import json
import os
import queue
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent
PYDEPS = ROOT_DIR / ".pydeps"
if PYDEPS.is_dir():
    sys.path.insert(0, str(PYDEPS))

import batch_download
import theme_pipeline
import work_links

PORT = int(os.environ.get("COLLECT_PORT", "8765"))
ROOT = Path(os.environ.get("COLLECT_OUTPUT", "")).expanduser() if os.environ.get("COLLECT_OUTPUT") else Path.home() / "Desktop" / "批量下载"
LOCK = threading.Lock()
QUEUE = queue.Queue()
JOBS = []
THEME_JOBS = []
NEXT_ID = 1
NEXT_THEME_ID = 1


def output_root():
    ROOT.mkdir(parents=True, exist_ok=True)
    return ROOT


class CollectHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        print("[collect] " + (fmt % args))

    def _cors(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Private-Network", "true")
        self.send_header("Cache-Control", "no-store")

    def _send(self, code, payload):
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self._cors()
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self):
        self.send_response(204)
        self._cors()
        self.end_headers()

    def _read_json(self):
        length = int(self.headers.get("Content-Length", "0") or 0)
        if length > 1_000_000:
            raise ValueError("请求过大")
        raw = self.rfile.read(length) if length else b"{}"
        data = json.loads(raw.decode("utf-8") or "{}")
        if not isinstance(data, dict):
            raise ValueError("请求格式不对")
        return data

    def do_GET(self):
        path = self.path.split("?", 1)[0]
        if path == "/api/health":
            import greenvideo_client
            playwright_ok = False
            try:
                import playwright  # noqa: F401
                playwright_ok = True
            except Exception:
                playwright_ok = False
            self._send(200, {
                "ok": True,
                "output": str(output_root()),
                "port": PORT,
                "greenvideo": greenvideo_client.cooldown_status(),
                "theme": {
                    "l2": sorted(theme_pipeline.L2_FIRST),
                    "l1": sorted(theme_pipeline.L1_ALWAYS),
                    "skip_theme": sorted(theme_pipeline.SKIP_THEME),
                    "extension_collect_ok": sorted(theme_pipeline.EXTENSION_COLLECT_OK),
                    "playwright": playwright_ok,
                    "cdp": __import__("theme_search_l1").CDP_ENDPOINT,
                    "cdp_ready": __import__("theme_search_l1").cdp_ready()[0],
                },
            })
            return
        if path == "/api/jobs":
            with LOCK:
                jobs = list(JOBS[-100:])
            self._send(200, {"jobs": jobs})
            return
        if path == "/api/theme-jobs":
            with LOCK:
                jobs = list(THEME_JOBS[-50:])
            self._send(200, {"theme_jobs": jobs})
            return
        self._send(404, {"ok": False, "error": "没有这个地址"})

    def do_POST(self):
        path = self.path.split("?", 1)[0]
        try:
            data = self._read_json()
        except Exception as exc:
            self._send(400, {"ok": False, "error": str(exc)})
            return
        if path == "/api/preview":
            links = data.get("links") or []
            if not isinstance(links, list) or len(links) > 800:
                self._send(400, {"ok": False, "error": "链接数量需要在 1 到 800 之间"})
                return
            theme = str(data.get("theme") or "")
            items, dropped = work_links.preview_links(links[:800], theme)
            matched = sum(1 for item in items if item.get("match"))
            platforms = {}
            for item in items:
                name = item.get("platform") or "其他"
                platforms[name] = platforms.get(name, 0) + 1
            try:
                audit = {
                    "ts": int(time.time()),
                    "theme": theme,
                    "raw_links": len(links),
                    "items": len(items),
                    "matched": matched,
                    "dropped": dropped,
                    "platforms": platforms,
                    "sample": [item.get("url") for item in items[:5]],
                }
                with (output_root() / "collect_audit.jsonl").open("a", encoding="utf-8") as handle:
                    handle.write(json.dumps(audit, ensure_ascii=False) + "\n")
            except Exception as exc:
                print(f"[collect] audit failed: {exc}", flush=True)
            self._send(200, {"ok": True, "items": items, "dropped": dropped, "matched": matched})
            return
        if path == "/api/jobs":
            urls = data.get("urls") or []
            if not isinstance(urls, list) or not urls or len(urls) > 300:
                self._send(400, {"ok": False, "error": "一次最多提交 300 条作品"})
                return
            dry_run = bool(data.get("dry_run"))
            added, skipped = enqueue(urls, dry_run)
            with LOCK:
                jobs = list(JOBS[-100:])
            self._send(200, {"ok": True, "added": added, "skipped": skipped, "jobs": jobs})
            return
        if path == "/api/theme-jobs":
            theme = str(data.get("theme") or "").strip()
            if not theme:
                self._send(400, {"ok": False, "error": "主题不能为空"})
                return
            platforms = data.get("platforms")
            if platforms is not None and not isinstance(platforms, list):
                self._send(400, {"ok": False, "error": "platforms 需要是数组"})
                return
            limit_each = data.get("limit_each", 12)
            try:
                limit_each = int(limit_each)
            except Exception:
                self._send(400, {"ok": False, "error": "limit_each 需要是数字"})
                return
            dry_run = bool(data.get("dry_run"))
            enqueue_download = bool(data.get("enqueue", True))
            headed = bool(data.get("headed"))
            job = create_theme_job(theme, platforms, limit_each, dry_run, enqueue_download, headed)
            self._send(200, {"ok": True, "theme_job": job})
            return
        self._send(404, {"ok": False, "error": "没有这个地址"})


def enqueue(urls, dry_run):
    global NEXT_ID
    added = 0
    skipped = 0
    with LOCK:
        for raw in urls:
            canonical = work_links.normalize_work_url(str(raw))
            if not canonical:
                skipped += 1
                continue
            existing = next((job for job in JOBS if job["url"] == canonical), None)
            if existing and existing["state"] in {"queued", "running", "ok"}:
                skipped += 1
                continue
            if existing and existing["state"] in {"fail", "skip"}:
                existing["state"] = "queued"
                existing["detail"] = ""
                existing["dry_run"] = dry_run
                QUEUE.put(existing["id"])
                added += 1
                continue
            job = {
                "id": NEXT_ID,
                "url": canonical,
                "state": "queued",
                "engine": "",
                "detail": "",
                "dry_run": dry_run,
            }
            NEXT_ID += 1
            JOBS.append(job)
            QUEUE.put(job["id"])
            added += 1
        if len(JOBS) > 400:
            del JOBS[:-400]
    return added, skipped


def create_theme_job(theme, platforms, limit_each, dry_run, enqueue_download, headed):
    global NEXT_THEME_ID
    with LOCK:
        job = {
            "id": NEXT_THEME_ID,
            "theme": theme,
            "platforms": theme_pipeline.normalize_platforms(platforms),
            "limit_each": limit_each,
            "dry_run": dry_run,
            "enqueue": enqueue_download,
            "headed": headed,
            "state": "queued",
            "count": 0,
            "added": 0,
            "skipped": 0,
            "detail": "",
            "reports": [],
            "sample": [],
        }
        NEXT_THEME_ID += 1
        THEME_JOBS.append(job)
        if len(THEME_JOBS) > 80:
            del THEME_JOBS[:-80]
        theme_id = job["id"]
    threading.Thread(
        target=theme_worker,
        args=(theme_id,),
        name=f"theme-{theme_id}",
        daemon=True,
    ).start()
    return job


def theme_worker(theme_id):
    with LOCK:
        job = next((item for item in THEME_JOBS if item["id"] == theme_id), None)
        if not job:
            return
        job["state"] = "running"
        theme = job["theme"]
        platforms = list(job["platforms"])
        limit_each = job["limit_each"]
        dry_run = job["dry_run"]
        enqueue_download = job["enqueue"]
        headed = job["headed"]
    try:
        payload = theme_pipeline.run_theme_search(
            theme,
            platforms=platforms,
            limit_each=limit_each,
            headed=headed,
        )
        theme_pipeline.write_audit(output_root(), payload)
        urls = [item["url"] for item in payload.get("items") or []]
        added = skipped = 0
        if enqueue_download and urls:
            added, skipped = enqueue(urls, dry_run)
        with LOCK:
            job["state"] = "ok" if payload.get("ok") else "fail"
            job["count"] = int(payload.get("count") or 0)
            job["added"] = added
            job["skipped"] = skipped
            job["reports"] = payload.get("reports") or []
            job["sample"] = urls[:8]
            job["detail"] = "" if payload.get("ok") else str(payload.get("error") or "主题搜索失败")
    except Exception as exc:
        with LOCK:
            job["state"] = "fail"
            job["detail"] = str(exc)


def worker():
    batch_download.brew_path()
    root = output_root()
    archive = root / ".yt-archive.txt"
    record = root / "记录.txt"
    while True:
        job_id = QUEUE.get()
        with LOCK:
            job = next((item for item in JOBS if item["id"] == job_id), None)
            if not job:
                QUEUE.task_done()
                continue
            job["state"] = "running"
            url = job["url"]
            dry_run = job["dry_run"]
        try:
            ok, status, detail = batch_download.process_url(url, root, archive, None, True, dry_run)
        except Exception as exc:
            ok, status, detail = False, "失败", str(exc)
        state = "skip" if status == "跳过" else ("ok" if ok else "fail")
        detail_text = batch_download.public_tail(detail)[:500]
        with LOCK:
            job["state"] = state
            job["engine"] = status
            job["detail"] = detail_text
        if not dry_run:
            batch_download.append_record(record, f"{state}\t{status}\t{url}\t{detail_text}")
        if not dry_run:
            time.sleep(1)
        QUEUE.task_done()


def main():
    output_root()
    theme_pipeline.self_check()
    threading.Thread(target=worker, name="collect-worker", daemon=True).start()
    ThreadingHTTPServer.allow_reuse_address = True
    try:
        server = ThreadingHTTPServer(("127.0.0.1", PORT), CollectHandler)
    except OSError as exc:
        print(f"端口 {PORT} 没有打开: {exc}", flush=True)
        raise
    print(f"收集服务已启动: http://127.0.0.1:{PORT}", flush=True)
    print(f"保存到: {output_root()}", flush=True)
    print("主题流水线: L1 Playwright + L2 yt-dlp → /api/theme-jobs", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("收集服务已停止", flush=True)
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
