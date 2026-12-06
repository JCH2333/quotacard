# -*- coding: utf-8 -*-
"""
QuotaCard 额度中枢
------------------------------------------------------------
PC 每 5 分钟 POST 一次快照；手机随时 GET。
中枢不抓取任何数据，只做存储 + 时间换算。

端点：
  POST /api/v1/ingest      PC 上报（需要 X-Quota-Token）
  GET  /api/v1/snapshot    最新快照（需要 token，?token= 或 header）
  GET  /healthz            无鉴权健康检查
  GET  /                   人看的调试页（需要 token，?token=）
"""
import json
import os
import sys
import time
import threading
import hmac
import hashlib
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, parse_qs, unquote

DATA_DIR = os.environ.get("QUOTA_DATA_DIR", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data"))
TOKEN_FILE = os.environ.get("QUOTA_TOKEN_FILE", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "token.txt"))
PORT = int(os.environ.get("QUOTA_PORT", "8460"))
BIND = os.environ.get("QUOTA_BIND", "127.0.0.1")
MAX_BODY = 256 * 1024
HISTORY_MAX_BYTES = 8 * 1024 * 1024

_lock = threading.Lock()
_token_cache = {"mtime": 0.0, "value": ""}


def read_token():
    try:
        st = os.stat(TOKEN_FILE)
    except OSError:
        return ""
    if st.st_mtime != _token_cache["mtime"]:
        with open(TOKEN_FILE, "r", encoding="utf-8") as f:
            _token_cache["value"] = f.read().strip()
        _token_cache["mtime"] = st.st_mtime
    return _token_cache["value"]


def sha(s):
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def snapshot_path():
    return os.path.join(DATA_DIR, "snapshot.json")


def history_path():
    return os.path.join(DATA_DIR, "history.jsonl")


def ensure_dir():
    os.makedirs(DATA_DIR, exist_ok=True)


def write_atomic(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def append_history(snap):
    p = history_path()
    try:
        if os.path.exists(p) and os.path.getsize(p) > HISTORY_MAX_BYTES:
            os.replace(p, p + ".1")
        with open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps({
                "received_at": snap.get("received_at"),
                "generated_at": snap.get("generated_at"),
                "digest": snap.get("digest"),
            }, ensure_ascii=False) + "\n")
    except OSError:
        pass


# ─────────────────────────── 归一化 ───────────────────────────

def num(v, default=None):
    try:
        if v is None:
            return default
        if isinstance(v, bool):
            return default
        f = float(v)
        if f != f or f in (float("inf"), float("-inf")):
            return default
        return f
    except (TypeError, ValueError):
        return default


def norm_window(w):
    """统一窗口：key/label/used_percent/resets_at(秒)/window_seconds"""
    if not isinstance(w, dict):
        return None
    used = num(w.get("used_percent"))
    resets = num(w.get("resets_at"))
    win_s = num(w.get("window_seconds"))
    if win_s is None:
        wm = num(w.get("window_minutes"))
        if wm is not None:
            win_s = wm * 60.0
    key = str(w.get("key") or "")[:32]
    label = str(w.get("label") or "")[:32]
    if not label:
        if win_s and abs(win_s - 18000) < 60:
            label = "5小时"
        elif win_s and abs(win_s - 604800) < 60:
            label = "7天"
        else:
            label = key or "窗口"
    return {
        "key": key,
        "label": label,
        "used_percent": None if used is None else round(used, 2),
        "window_seconds": None if win_s is None else int(win_s),
        "resets_at": None if resets is None else int(resets),
    }


def norm_provider(p):
    if not isinstance(p, dict):
        return None
    pid = str(p.get("id") or "").strip()[:32]
    if not pid:
        return None
    wins = []
    for w in (p.get("windows") or [])[:8]:
        nw = norm_window(w)
        if nw:
            wins.append(nw)
    return {
        "id": pid,
        "name": str(p.get("name") or pid)[:48],
        "vendor": str(p.get("vendor") or "")[:48],
        "plan": str(p.get("plan") or "")[:48],
        "account": str(p.get("account") or "")[:96],
        "ok": bool(p.get("ok", True)),
        "error": (str(p.get("error"))[:200] if p.get("error") else None),
        "captured_at": int(num(p.get("captured_at"), 0) or 0),
        "windows": wins,
    }


def norm_snapshot(raw, remote_addr):
    now = int(time.time())
    provs = []
    for p in (raw.get("providers") or [])[:16]:
        np_ = norm_provider(p)
        if np_:
            provs.append(np_)
    gen = int(num(raw.get("generated_at"), now) or now)
    if abs(gen - now) > 86400:
        gen = now
    canon = json.dumps({"g": gen, "p": provs}, sort_keys=True, ensure_ascii=False)
    return {
        "schema": 1,
        "received_at": now,
        "generated_at": gen,
        "device": str(raw.get("device") or "")[:64],
        "client_ip": remote_addr,
        "digest": sha(canon)[:16],
        "providers": provs,
    }


# ─────────────────────────── 时间换算 ───────────────────────────

def decorate(snap, now=None):
    """叠加实时换算：剩多久、数据多旧、是否已过重置点。不改动原始字段。"""
    now = int(now if now is not None else time.time())
    out = json.loads(json.dumps(snap))
    out["server_time"] = now
    out["age_seconds"] = max(0, now - int(snap.get("received_at") or now))
    for p in out.get("providers") or []:
        cap = int(p.get("captured_at") or snap.get("generated_at") or now)
        p["data_age_seconds"] = max(0, now - cap)
        newest = None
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
            w["reset_at_iso"] = time.strftime("%Y-%m-%dT%H:%M:%S+08:00", time.localtime(r))
            if newest is None or int(r) < newest:
                newest = int(r)
    return out


# ─────────────────────────── HTTP ───────────────────────────

class Handler(BaseHTTPRequestHandler):
    server_version = "QuotaHub/1.0"
    protocol_version = "HTTP/1.1"

    def log_message(self, fmt, *args):
        sys.stderr.write("%s [%s] %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"),
                                           self.client_address[0], fmt % args))

    # ---- 工具 ----
    def _send(self, code, body, ctype="application/json; charset=utf-8", extra=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _err(self, code, msg):
        self._send(code, {"ok": False, "error": msg})

    def _token_ok(self):
        want = read_token()
        if not want:
            return False
        got = self.headers.get("X-Quota-Token") or ""
        if not got:
            q = parse_qs(urlparse(self.path).query)
            got = (q.get("token") or [""])[0]
        if not got:
            return False
        return hmac.compare_digest(got, want)

    # ---- 路由 ----
    def do_GET(self):
        u = urlparse(self.path)
        path = unquote(u.path)

        if path == "/healthz":
            snap = None
            try:
                with open(snapshot_path(), "r", encoding="utf-8") as f:
                    snap = json.load(f)
            except (OSError, ValueError):
                pass
            now = int(time.time())
            self._send(200, {
                "ok": True,
                "now": now,
                "has_snapshot": snap is not None,
                "age_seconds": (now - int(snap.get("received_at") or now)) if snap else None,
                "providers": [p.get("id") for p in (snap or {}).get("providers", [])],
            })
            return

        if path in ("/api/v1/snapshot", "/api/v1/snapshot/"):
            if not self._token_ok():
                self._err(401, "bad token")
                return
            try:
                with open(snapshot_path(), "r", encoding="utf-8") as f:
                    snap = json.load(f)
            except (OSError, ValueError):
                self._send(200, {"schema": 1, "empty": True, "server_time": int(time.time()),
                                 "providers": []})
                return
            self._send(200, decorate(snap))
            return

        if path in ("/api/v1/history",):
            if not self._token_ok():
                self._err(401, "bad token")
                return
            q = parse_qs(u.query)
            try:
                n = min(2000, max(1, int((q.get("n") or ["200"])[0])))
            except ValueError:
                n = 200
            rows = []
            try:
                with open(history_path(), "r", encoding="utf-8") as f:
                    for line in f.readlines()[-n:]:
                        try:
                            rows.append(json.loads(line))
                        except ValueError:
                            pass
            except OSError:
                pass
            self._send(200, {"ok": True, "rows": rows})
            return

        if path in ("/", "/index.html"):
            if not self._token_ok():
                self._send(401, PAGE_NOAUTH, "text/html; charset=utf-8")
                return
            try:
                with open(snapshot_path(), "r", encoding="utf-8") as f:
                    snap = json.load(f)
            except (OSError, ValueError):
                self._send(200, PAGE_EMPTY, "text/html; charset=utf-8")
                return
            self._send(200, render_page(decorate(snap)), "text/html; charset=utf-8")
            return

        self._err(404, "not found")

    def do_POST(self):
        u = urlparse(self.path)
        if u.path not in ("/api/v1/ingest", "/api/v1/ingest/"):
            self._err(404, "not found")
            return
        if not self._token_ok():
            self._err(401, "bad token")
            return
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            self._err(400, "bad length")
            return
        if length <= 0 or length > MAX_BODY:
            self._err(400, "body size")
            return
        raw_bytes = self.rfile.read(length)
        try:
            raw = json.loads(raw_bytes.decode("utf-8"))
        except (ValueError, UnicodeDecodeError) as e:
            self._err(400, "bad json: %s" % e)
            return
        if not isinstance(raw, dict):
            self._err(400, "object required")
            return
        remote = self.headers.get("X-Real-IP") or self.client_address[0]
        snap = norm_snapshot(raw, remote)
        with _lock:
            ensure_dir()
            write_atomic(snapshot_path(), snap)
            append_history(snap)
        self._send(200, {"ok": True, "received_at": snap["received_at"],
                         "digest": snap["digest"],
                         "providers": len(snap["providers"])})


PAGE_NOAUTH = """<!doctype html><meta charset=utf-8><title>额度中枢</title>
<body style="font:16px/1.6 system-ui;background:#111;color:#ddd;padding:40px">
<h2>需要访问令牌</h2><p>在地址后加 <code>?token=...</code></p></body>"""

PAGE_EMPTY = """<!doctype html><meta charset=utf-8><title>额度中枢</title>
<body style="font:16px/1.6 system-ui;background:#111;color:#ddd;padding:40px">
<h2>还没有任何数据</h2><p>等 PC 端上报一次。</p></body>"""


def esc(s):
    return (str(s).replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
            .replace('"', "&quot;"))


def fmt_rem(sec):
    if sec is None:
        return "—"
    if sec <= 0:
        return "已重置"
    d, r = divmod(int(sec), 86400)
    h, r = divmod(r, 3600)
    m = r // 60
    if d:
        return "%d天%d小时" % (d, h)
    if h:
        return "%d小时%d分" % (h, m)
    return "%d分" % max(1, m)


def render_page(snap):
    rows = []
    for p in snap.get("providers") or []:
        wins = []
        for w in p.get("windows") or []:
            pct = w.get("used_percent")
            pw = 0 if pct is None else max(0, min(100, pct))
            wins.append(
                '<div class="w"><div class="wl"><span>%s</span>'
                '<span class="r">%s</span></div>'
                '<div class="bar"><i style="width:%.1f%%"></i></div>'
                '<div class="wn">%s · %s</div></div>'
                % (esc(w.get("label") or w.get("key")),
                   "—" if pct is None else "%.1f%%" % pct, pw,
                   "—" if pct is None else "%.1f%%" % pct,
                   esc(fmt_rem(w.get("remaining_seconds")))))
        note = ""
        if not p.get("ok"):
            note = '<div class="err">%s</div>' % esc(p.get("error") or "读取失败")
        age = p.get("data_age_seconds") or 0
        rows.append(
            '<div class="card"><div class="hd"><b>%s</b><span>%s%s</span></div>%s%s'
            '<div class="ft">数据 %d 分钟前</div></div>'
            % (esc(p.get("name")), esc(p.get("vendor")),
               (" · " + esc(p.get("plan"))) if p.get("plan") else "",
               note, "".join(wins) if wins else '<div class="err">无数据</div>',
               age // 60))
    return """<!doctype html><html lang=zh-CN><meta charset=utf-8>
<meta name=viewport content="width=device-width,initial-scale=1">
<title>AI 额度</title>
<style>
*{box-sizing:border-box}
body{margin:0;padding:16px;background:#0d0f13;color:#e6e8ee;
     font:15px/1.5 -apple-system,"PingFang SC","Microsoft YaHei",system-ui,sans-serif}
h1{font-size:17px;margin:0 0 14px;color:#9aa4b2;font-weight:600}
.card{background:#171b22;border:1px solid #232833;border-radius:14px;padding:14px;margin-bottom:12px}
.hd{display:flex;justify-content:space-between;align-items:baseline;margin-bottom:10px}
.hd b{font-size:16px}
.hd span{font-size:12px;color:#7d8797}
.w{margin:10px 0}
.wl{display:flex;justify-content:space-between;font-size:13px;margin-bottom:5px}
.wl .r{font-variant-numeric:tabular-nums;font-weight:600}
.bar{height:7px;background:#252b36;border-radius:4px;overflow:hidden}
.bar i{display:block;height:100%;background:linear-gradient(90deg,#3d8bfd,#6ea8ff);border-radius:4px}
.wn{font-size:11px;color:#6f7887;margin-top:4px}
.ft{font-size:11px;color:#5c6473;margin-top:10px;border-top:1px solid #232833;padding-top:8px}
.err{font-size:12px;color:#ff8a8a;background:#2a1a1a;padding:6px 8px;border-radius:8px;margin:6px 0}
</style>
<h1>AI 额度 · 更新于 %s</h1>
%s
</html>""" % (time.strftime("%m-%d %H:%M:%S", time.localtime(snap.get("received_at") or time.time())),
              "".join(rows))


def main():
    ensure_dir()
    if not read_token():
        sys.stderr.write("FATAL: token file empty or missing: %s\n" % TOKEN_FILE)
        sys.exit(2)
    srv = ThreadingHTTPServer((BIND, PORT), Handler)
    srv.daemon_threads = True
    sys.stderr.write("quota_hub listening on %s:%d\n" % (BIND, PORT))
    srv.serve_forever()


if __name__ == "__main__":
    main()