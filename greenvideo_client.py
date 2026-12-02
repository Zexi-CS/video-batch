import base64
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

from cryptography.hazmat.primitives import padding as crypto_padding
from cryptography.hazmat.primitives.asymmetric import padding as rsa_padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives.serialization import load_pem_public_key

import batch_download

API_KEYS = "https://greenvideo.cc/api/auth/keys"
API_EXTRACT = "https://greenvideo.cc/api/video/cnSimpleExtract"
AES_IV = base64.b64decode("a2Vkb3VAODk4OSE2MzIzMw==")
UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
)
CAPTCHA_MARKS = ("验证码", "captcha", "verifycode", "请完成验证")
RATE_MARKS = ("429", "rate limited", "error 1015", "too many requests")
COOLDOWN_STEPS = (10 * 60, 20 * 60, 40 * 60)
STATE_PATH = Path.home() / "Desktop" / "批量下载" / ".greenvideo_state.json"


class GreenVideoError(Exception):
    pass


class GreenVideoCooldown(GreenVideoError):
    pass


def _load_state():
    if not STATE_PATH.exists():
        return {"hits": 0, "until": 0, "reason": ""}
    try:
        data = json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"hits": 0, "until": 0, "reason": ""}
    if not isinstance(data, dict):
        return {"hits": 0, "until": 0, "reason": ""}
    return {
        "hits": int(data.get("hits") or 0),
        "until": float(data.get("until") or 0),
        "reason": str(data.get("reason") or ""),
    }


def _save_state(state):
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    STATE_PATH.write_text(json.dumps(state, ensure_ascii=False, indent=2), encoding="utf-8")


def cooldown_status():
    state = _load_state()
    now = time.time()
    remain = max(0, int(state["until"] - now))
    return {
        "active": remain > 0,
        "remain_sec": remain,
        "hits": state["hits"],
        "reason": state["reason"],
        "until": state["until"],
    }


def _guard_or_raise():
    status = cooldown_status()
    if not status["active"]:
        return
    minutes = max(1, (status["remain_sec"] + 59) // 60)
    raise GreenVideoCooldown(
        f"GreenVideo 冷却中，约 {minutes} 分钟后自动再开。"
        f"第 {status['hits']} 次触发：{status['reason'] or '验证码/限流'}。"
        "冷却期内会先改走其他本机引擎。"
    )


def _trip(reason):
    state = _load_state()
    hits = min(int(state["hits"]) + 1, len(COOLDOWN_STEPS))
    wait = COOLDOWN_STEPS[hits - 1]
    state = {"hits": hits, "until": time.time() + wait, "reason": reason}
    _save_state(state)
    minutes = wait // 60
    raise GreenVideoCooldown(
        f"{reason}。已按标准进入冷却 {minutes} 分钟（第 {hits}/{len(COOLDOWN_STEPS)} 档）。"
        "到期后会自动再试 GreenVideo；不会自动填写验证码。"
    )


def _clear_cooldown():
    _save_state({"hits": 0, "until": 0, "reason": ""})


def _headers():
    return {
        "User-Agent": UA,
        "Origin": "https://greenvideo.cc",
        "Referer": "https://greenvideo.cc/",
        "Accept": "application/json, text/plain, */*",
        "kdsystem": "GreenVideo",
    }


def _request(url, data=None, timeout=20):
    headers = _headers()
    body = None
    if data is not None:
        body = data.encode("utf-8") if isinstance(data, str) else data
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=body, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            payload = response.read()
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", "replace")[:300]
        blob = f"{exc.code} {detail}".lower()
        if exc.code == 429 or any(mark in blob for mark in RATE_MARKS):
            _trip("GreenVideo 触发限流")
        if any(mark.lower() in blob for mark in CAPTCHA_MARKS):
            _trip("GreenVideo 要求验证码")
        raise GreenVideoError(f"解析服务返回 {exc.code} {detail}") from exc
    text = payload.decode("utf-8", "replace")
    lowered = text.lower()
    if any(mark.lower() in lowered for mark in CAPTCHA_MARKS):
        _trip("GreenVideo 要求验证码")
    if any(mark in lowered for mark in RATE_MARKS):
        _trip("GreenVideo 触发限流")
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        raise GreenVideoError("解析服务没有返回可识别的结果") from exc


def _aes_key(k1, k2):
    pem = f"-----BEGIN PUBLIC KEY-----\n{k1}\n-----END PUBLIC KEY-----".encode("utf-8")
    public_key = load_pem_public_key(pem)
    numbers = public_key.public_numbers()
    encrypted = int.from_bytes(base64.b64decode(k2), "big")
    plain = pow(encrypted, numbers.e, numbers.n).to_bytes(public_key.key_size // 8, "big")
    mark = plain.find(b"\x00", 2)
    return (plain[mark + 1:] if mark != -1 else plain.lstrip(b"\x00")).decode("utf-8")


def _encrypt(video_url, k1, k2):
    pem = f"-----BEGIN PUBLIC KEY-----\n{k1}\n-----END PUBLIC KEY-----".encode("utf-8")
    public_key = load_pem_public_key(pem)
    raw = json.dumps({"url": video_url}, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    padder = crypto_padding.PKCS7(128).padder()
    padded = padder.update(raw) + padder.finalize()
    encryptor = Cipher(algorithms.AES(_aes_key(k1, k2).encode("utf-8")), modes.CBC(AES_IV)).encryptor()
    aes_text = base64.b64encode(encryptor.update(padded) + encryptor.finalize())
    chunk_size = public_key.key_size // 8 - 11
    chunks = [
        public_key.encrypt(aes_text[index:index + chunk_size], rsa_padding.PKCS1v15())
        for index in range(0, len(aes_text), chunk_size)
    ]
    return base64.b64encode(b"".join(chunks))


def parse_url(url):
    _guard_or_raise()
    keys = _request(API_KEYS)
    data = keys.get("data") if isinstance(keys, dict) else None
    if not isinstance(data, dict) or not data.get("k1") or not data.get("k2"):
        message = keys.get("message") if isinstance(keys, dict) else ""
        if any(mark.lower() in str(message).lower() for mark in CAPTCHA_MARKS):
            _trip("GreenVideo 要求验证码")
        raise GreenVideoError(message or "解析服务没有给出密钥")
    encrypted = _encrypt(url, data["k1"], data["k2"])
    result = _request(API_EXTRACT, encrypted)
    if not isinstance(result, dict):
        raise GreenVideoError("解析服务没有返回作品信息")
    body = result.get("data") if isinstance(result.get("data"), dict) else None
    if not body:
        message = str(result.get("message") or result.get("msg") or "没有解析出作品")
        if any(mark.lower() in message.lower() for mark in CAPTCHA_MARKS):
            _trip("GreenVideo 要求验证码")
        raise GreenVideoError(message)
    items = [item for item in body.get("videoItemVoList") or [] if isinstance(item, dict) and str(item.get("baseUrl") or "").startswith("http")]
    if not items:
        raise GreenVideoError("解析结果里没有可下载的视频或图片")
    _clear_cooldown()
    return {
        "title": str(body.get("displayTitle") or body.get("vid") or "未命名作品"),
        "items": items,
    }


def _kind(item):
    file_type = str(item.get("fileType") or "").lower()
    quality = str(item.get("quality") or "")
    if file_type == "audio" or quality == "音频":
        return "audio"
    if file_type == "image" or quality == "封面":
        return "image"
    return "video"


def _download(url, dest, referer):
    request = urllib.request.Request(url, headers={"User-Agent": UA, "Referer": referer})
    with urllib.request.urlopen(request, timeout=120) as response:
        dest.write_bytes(response.read())


def download_parsed(parsed, folder, page_url):
    folder.mkdir(parents=True, exist_ok=True)
    title = batch_download.safe_name(parsed["title"])
    videos = [item for item in parsed["items"] if _kind(item) == "video"]
    audios = [item for item in parsed["items"] if _kind(item) == "audio"]
    images = [item for item in parsed["items"] if _kind(item) == "image" and str(item.get("quality") or "") != "封面"]
    covers = [item for item in parsed["items"] if _kind(item) == "image"]
    saved = []
    if videos:
        videos.sort(key=lambda item: item.get("size") or 0, reverse=True)
        video = videos[0]
        video_path = folder / f"{title}.mp4"
        _download(video["baseUrl"], video_path, page_url)
        audio_url = video.get("audioUrl") if str(video.get("audioUrl") or "").startswith("http") else ""
        if not audio_url and audios:
            audios.sort(key=lambda item: item.get("size") or 0, reverse=True)
            audio_url = audios[0]["baseUrl"]
        if audio_url:
            audio_path = folder / f"{title}.audio.m4a"
            _download(audio_url, audio_path, page_url)
            merged = folder / f"{title}.merged.mp4"
            code, output = batch_download.run_cmd([
                "/opt/homebrew/bin/ffmpeg", "-y", "-i", str(video_path), "-i", str(audio_path),
                "-c", "copy", str(merged),
            ], 180)
            if code == 0 and merged.exists():
                video_path.unlink(missing_ok=True)
                audio_path.unlink(missing_ok=True)
                merged.rename(video_path)
            else:
                raise GreenVideoError(batch_download.public_tail(output) or "音视频合并失败")
        saved.append(str(video_path))
    picture_items = images or ([] if videos else covers)
    for index, item in enumerate(picture_items, 1):
        ext = ".jpg"
        path = folder / f"{title}-{index:02d}{ext}"
        _download(item["baseUrl"], path, page_url)
        saved.append(str(path))
    if not saved:
        raise GreenVideoError("没有保存到文件")
    return saved


def fetch(url, root):
    parsed = parse_url(url)
    folder = Path(root) / "GreenVideo" / batch_download.safe_name(parsed["title"])
    saved = download_parsed(parsed, folder, url)
    kinds = "视频" if any(path.endswith(".mp4") for path in saved) else "图片"
    return True, f"GreenVideo {kinds} {len(saved)} 个，目录 {folder}"
