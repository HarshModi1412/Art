"""Tell IndexNow (Bing, and through it ChatGPT search, plus Yandex, Seznam and
Naver) about the public pages, once per deploy, from the live server itself.

WHY HERE AND NOT ONLY IN scripts/indexnow_ping.py
-------------------------------------------------
The script needs someone to run it after every deploy, and nobody does. The
live server already knows its own pages and its own key, and it can reach the
IndexNow endpoint, so it does the telling itself, a little after it starts.

It runs only when all of these hold, so tests, scripts and local runs never
send anything:
  * INDEXNOW_KEY is set (the same key /indexnow.txt serves);
  * the app runs on Render (Render sets RENDER), or INDEXNOW_AUTOPING=on;
  * INDEXNOW_AUTOPING is not "off";
  * the first public request arrived on a real public host, not localhost and
    not the *.onrender.com address, because the key file must live on the host
    whose URLs are sent.
Only this site's own public page URLs are sent, nothing about any seller.
"""
from __future__ import annotations

import json
import logging
import os
import re
import threading
import time
import urllib.error
import urllib.request

log = logging.getLogger(__name__)

ENDPOINT = "https://api.indexnow.org/indexnow"
_GUARD = threading.Lock()
_STARTED = False
last_result: str = ""          # for /api/health style checks and tests


def _key() -> str:
    key = (os.getenv("INDEXNOW_KEY") or "").strip()
    return key if re.fullmatch(r"[A-Za-z0-9-]{8,128}", key) else ""


def enabled() -> bool:
    flag = (os.getenv("INDEXNOW_AUTOPING") or "").strip().lower()
    if flag in ("off", "0", "false", "no"):
        return False
    if not _key():
        return False
    return bool(os.getenv("RENDER")) or flag in ("on", "1", "true", "yes")


def _public_host(base: str) -> str:
    host = re.sub(r"^https?://", "", base or "").split("/")[0].split(":")[0].lower()
    if not host or "." not in host or host in ("localhost", "127.0.0.1"):
        return ""
    if host.endswith(".onrender.com"):
        return ""
    return host


def payload(base: str, paths: list[str]) -> dict | None:
    """The request body, or None when there is nothing safe to send."""
    key, host = _key(), _public_host(base)
    if not key or not host:
        return None
    root = f"https://{host}"
    urls = []
    for p in paths:
        if isinstance(p, str) and p.startswith("/") and not p.startswith("//"):
            u = root + p
            if u not in urls:
                urls.append(u)
    if not urls:
        return None
    return {"host": host, "key": key, "keyLocation": f"{root}/indexnow.txt", "urlList": urls}


def send(body: dict) -> str:
    req = urllib.request.Request(
        ENDPOINT, data=json.dumps(body).encode(), method="POST",
        headers={"Content-Type": "application/json; charset=utf-8",
                 "User-Agent": "OneTapManager-IndexNow/1.0"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return f"accepted {len(body['urlList'])} URLs (HTTP {r.status})"
    except urllib.error.HTTPError as e:
        return f"answered HTTP {e.code}"
    except Exception as e:  # noqa: BLE001 - a ping must never hurt the app
        return f"failed: {type(e).__name__}"


def ensure_ping(base: str, paths_fn, delay: float = 45.0) -> bool:
    """Start one background ping per process. paths_fn returns the paths to send;
    it is called in the thread, after the delay, so the app has finished booting
    and the key file is being served."""
    global _STARTED
    if _STARTED or not enabled() or not _public_host(base):
        return False
    with _GUARD:
        if _STARTED:
            return False
        _STARTED = True

    def run():
        global last_result
        time.sleep(delay)
        try:
            body = payload(base, list(paths_fn()))
            last_result = send(body) if body else "nothing to send"
        except Exception as e:  # noqa: BLE001
            last_result = f"failed: {type(e).__name__}"
        print(f"IndexNow ping {last_result}", flush=True)   # Render shows stdout

    threading.Thread(target=run, daemon=True, name="indexnow-ping").start()
    return True
