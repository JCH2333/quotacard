# -*- coding: utf-8 -*-
"""
局域网模式：不起独立服务端，电脑自己提供 HTTP 接口。

  python local_server.py

默认监听 0.0.0.0:8460，每 5 分钟自动采集一次。
手机 config 里填 http://你的局域网IP:8460

⚠️ 只建议在家里的 WiFi 用。它是明文 HTTP，没有 TLS。
"""
import os
import sys
import json
import time
import threading
import hmac
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import collect   # noqa: E402

PORT = int(os.environ.get("QUOTA_PORT", "8460"))
BIND = os.environ.get("QUOTA_BIND", "0.0.0.0")
EVERY = int(os.environ.get("QUOTA_EVERY", "300"))       # 秒
TOKEN = os.environ.get("QUOTA_TOKEN", "")

_lock = threading.Lock()
_cache = {"at": 0, "snap": None}


def pull():
    """采集一次，结果放进 _cache。"""
    try:
        cfg, _ = collect.load_config()
    except SystemExit:
        return
    snap = collect.build(cfg)
    with _lock:
        _cache["at"] = int(time.time())
        _cache["snap"] = snap
    good = sum(1 for p in snap["providers"] if p.get("ok"))
    sys.stderr.write("[%s] 采集 %d/%d\n" % (
        time.strftime("%H:%M:%S"), good, len(snap["providers"])))


def loop():
    while True:
        pull()
        time.sleep(EVERY)


def decorate(snap):
    """叠加 remaining_seconds / reset_passed。"""
    now = int(time.time())
    out = json.loads(json.dumps(snap))
    out["server_time"] = now
    out["age_seconds"] = max(0, now - int(_cache["at"] or now))
    for p in out.get("providers") or []:
        cap = int(p.get("captured_at") or snap.get("generated_at") or now)
        p["data_age_seconds"] = max(0, now - cap)
        for w in p.get("windows") or []:
            r = w.get("resets_at")
            if not r:
                w["remaining_seconds"] = None
                w["reset_passed"] = None
                w["reset_at_iso"] = None
                continue
            rem = int(r) - now
            w["remaining_seconds"] = rem
            w["reset_passed"] = rem <= 0
            w["reset_at_iso"] = time.strftime("%Y-%m-%dT%H:%M:%S%z", time.localtime(r))
    return out


class H(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *a):
        pass

    def _send(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _tok_ok(self):
        if not TOKEN:
            return True
        q = parse_qs(urlparse(self.path).query)
        got = (q.get("token") or [""])[0]
        return hmac.compare_digest(got, TOKEN)

    def do_GET(self):
        p = urlparse(self.path).path
        if p == "/healthz":
            self._send(200, {"ok": True, "at": _cache["at"]})
            return
        if p.rstrip("/") == "/api/v1/snapshot":
            if not self._tok_ok():
                self._send(401, {"ok": False, "error": "bad token"})
                return
            if not _cache["snap"]:
                self._send(200, {"schema": 1, "empty": True,
                                 "server_time": int(time.time()), "providers": []})
                return
            self._send(200, decorate(_cache["snap"]))
            return
        self._send(404, {"ok": False, "error": "not found"})

    def do_POST(self):
        # 局域网模式下不收上报，想让手机触发刷新用这个
        p = urlparse(self.path).path
        if p.rstrip("/") == "/api/v1/refresh":
            threading.Thread(target=pull, daemon=True).start()
            self._send(200, {"ok": True})
            return
        self._send(404, {"ok": False, "error": "not found"})


def main():
    sys.stderr.write("QuotaCard 局域网模式\n")
    sys.stderr.write("  监听 %s:%d  每 %d 秒采集\n" % (BIND, PORT, EVERY))
    if not TOKEN:
        sys.stderr.write("  ⚠️ 没设 QUOTA_TOKEN，局域网内任何人都能读\n")
    threading.Thread(target=loop, daemon=True).start()
    ThreadingHTTPServer((BIND, PORT), H).serve_forever()


if __name__ == "__main__":
    main()
