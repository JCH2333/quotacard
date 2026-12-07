# -*- coding: utf-8 -*-
"""
QuotaCard 采集器
================================================================
读本地各订阅的额度 → 归一化 → POST 到额度中枢。跑一次就退出。

不常驻、不联网抓供应商（http-json 源除外，那是用户自己配的接口）。
全程只读：不改任何供应商的配置 / 凭据 / 缓存。

用法
----------------------------------------------------------------
  python collect.py                # 采集并上报
  python collect.py --dry          # 采集并打印，不上报
  python collect.py --json         # 只输出 JSON
  python collect.py -c my.json     # 指定配置文件
"""
import os
import sys
import json
import time
import glob
import urllib.request
import urllib.error

H = os.path.expanduser("~")
NOW = int(time.time())

if sys.stdout is not None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_CFG = os.path.join(HERE, "..", "config.json")


# ══════════════════════════════════════════════════════════
#  配置
# ══════════════════════════════════════════════════════════
def load_config(path=None):
    p = path or os.environ.get("QUOTACARD_CONFIG") or DEFAULT_CFG
    p = os.path.abspath(p)
    if not os.path.isfile(p):
        sys.stderr.write("找不到配置文件: %s\n" % p)
        sys.stderr.write("先复制 config.example.json 为 config.json 再改。\n")
        sys.exit(2)
    with open(p, encoding="utf-8") as f:
        return json.load(f), p


def num(v, default=None):
    try:
        if v is None or isinstance(v, bool):
            return default
        f = float(v)
        if f != f or f in (float("inf"), float("-inf")):
            return default
        return f
    except (TypeError, ValueError):
        return default


def iso_to_epoch(s):
    """ISO8601 → 秒。支持 Z / +08:00 / 无时区（按 UTC）。"""
    if not s:
        return None
    import datetime as dt
    s = s.strip()
    if s.endswith("Z"):
        s = s[:-1] + "+00:00"
    try:
        d = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        try:
            d = dt.datetime.strptime(s[:19], "%Y-%m-%dT%H:%M:%S")
        except ValueError:
            return None
    if d.tzinfo is None:
        d = d.replace(tzinfo=dt.timezone.utc)
    return int(d.timestamp())


def pick_win(seconds):
    if seconds is None:
        return None, None
    if abs(seconds - 18000) <= 90:
        return "five_hour", "5小时"
    if abs(seconds - 604800) <= 3600:
        return "seven_day", "7天"
    if seconds >= 86400:
        return "w%d" % seconds, "%d天" % round(seconds / 86400)
    return "w%d" % seconds, "%d小时" % round(seconds / 3600)


# ══════════════════════════════════════════════════════════
#  数据源
# ══════════════════════════════════════════════════════════
def _codex_tail(f, max_bytes=262144):
    """从文件尾部倒着找最后一条含 rate_limits 的记录。"""
    with open(f, "rb") as fh:
        fh.seek(0, 2)
        pos = fh.tell()
        data = b""
        while pos > 0 and len(data) < max_bytes:
            step = min(65536, pos)
            pos -= step
            fh.seek(pos)
            data = fh.read(step) + data
            for ln in reversed(data.split(b"\n")):
                if b"rate_limits" in ln and b"token_count" in ln:
                    try:
                        return json.loads(ln.decode("utf-8", "replace"))
                    except ValueError:
                        continue
    return None


def _codex_last_known(files, limit=10):
    """
    回溯最近若干个会话，找最后一次 primary/secondary 非空的记录。

    Codex 的额度用光后会把 primary 直接置 null —— 那时窗口信息就丢了，
    但 resets_at 和 window_minutes 在历史记录里还在。用它们判断"是不是
    还在同一个周期里"，就能把 null 正确解读成"已用尽 100%"。
    """
    for f in files[:limit]:
        try:
            obj = _codex_tail(f)
        except OSError:
            continue
        if not obj:
            continue
        rl = obj.get("payload", {}).get("rate_limits") or {}
        if rl.get("primary") or rl.get("secondary"):
            return rl, int(os.path.getmtime(f))
    return None, 0


def src_codex(card):
    """
    OpenAI Codex CLI：会话文件尾部的 rate_limits。

    重要：primary/secondary 为 null 时**不是没数据，而是额度用光了**。
    Codex 在额度耗尽后不再下发窗口，只留 plan_type。
    所以这里回溯历史找最后的 resets_at / window_minutes，
    若当前时间还在那个周期内，就把 null 解释成已用尽（100%）。
    """
    out = {"ok": False, "windows": []}
    base = os.path.join(H, ".codex", "sessions")
    files = sorted(glob.glob(os.path.join(base, "**", "rollout-*.jsonl"), recursive=True),
                   key=os.path.getmtime, reverse=True)
    if not files:
        out["error"] = "没有 Codex 会话记录"
        return out

    f = files[0]
    obj = _codex_tail(f)
    if obj is None:
        out["error"] = "会话里没有 rate_limits"
        return out

    rl = obj.get("payload", {}).get("rate_limits") or {}
    out["plan"] = rl.get("plan_type") or ""

    live = []
    for key in ("primary", "secondary"):
        w = rl.get(key)
        if isinstance(w, dict):
            live.append((key, w))

    for key, w in live:
        wm = num(w.get("window_minutes"), 0)
        k, label = pick_win(wm * 60 if wm else None)
        out["windows"].append({
            "key": k or key,
            "label": label or ("%d分钟" % wm if wm else "窗口"),
            "used_percent": num(w.get("used_percent")),
            "window_seconds": int(wm * 60) if wm else None,
            "resets_at": num(w.get("resets_at")),
        })

    if out["windows"]:
        out["captured_at"] = int(os.path.getmtime(f))
        out["ok"] = True
        return out

    # ── 窗口全为 null：判断是"用尽"还是"从没记录" ──
    hist, hist_at = _codex_last_known(files)
    now = time.time()

    if hist:
        built = False
        for key in ("primary", "secondary"):
            w = hist.get(key)
            if not isinstance(w, dict):
                continue
            wm = num(w.get("window_minutes"), 0)
            resets = num(w.get("resets_at"))
            k, label = pick_win(wm * 60 if wm else None)

            # 还在同一个窗口期内 → 额度确实用光了
            if resets and now < resets:
                out["windows"].append({
                    "key": k or key,
                    "label": label or "窗口",
                    "used_percent": 100.0,
                    "window_seconds": int(wm * 60) if wm else None,
                    "resets_at": int(resets),
                    "exhausted": True,
                })
                built = True
            # 已过重置点但 Codex 还没刷新记录 → 显示 0%，等它下次上报
            elif resets:
                out["windows"].append({
                    "key": k or key,
                    "label": label or "窗口",
                    "used_percent": 0.0,
                    "window_seconds": int(wm * 60) if wm else None,
                    "resets_at": int(resets),
                    "stale_reset": True,
                })
                built = True

        if built:
            out["ok"] = True
            out["captured_at"] = hist_at or int(os.path.getmtime(f))
            out["note"] = "额度已用尽，等重置"
            return out

    # 历史里也没有可用的窗口信息
    age_h = (now - os.path.getmtime(f)) / 3600
    if age_h > 24:
        out["error"] = "Codex 已经 %.0f 天没记录额度了，用一次 Codex 试试" % (age_h / 24)
    else:
        out["error"] = "Codex 没返回额度窗口，也没找到历史记录"
    return out


def src_claude_store(card):
    """Claude：读用量条插件写进 store 的快照（引擎官方 rateLimits 转存）。"""
    out = {"ok": False, "windows": []}
    d = os.path.join(H, ".claude", "plugins", "store")
    cands = []
    for pat in ("usage-band_*.json", "token-weather-usage_inline-*.json"):
        cands += glob.glob(os.path.join(d, pat))
    if not cands:
        out["error"] = "找不到 Claude 插件 store"
        return out
    cands.sort(key=os.path.getmtime, reverse=True)
    best = None
    for f in cands[:6]:
        try:
            raw = json.load(open(f, encoding="utf-8", errors="replace"))
        except (OSError, ValueError):
            continue
        quota = raw.get("usage-band:quota")
        if not quota:
            # token-weather 的键名
            q2 = raw.get("limits")
            if isinstance(q2, dict) and isinstance(q2.get("list"), list):
                quota = {"at": q2.get("at"), "list_raw": q2["list"]}
        if quota:
            best = (f, quota)
            break
    if not best:
        out["error"] = "Claude 插件还没写入额度（发一条消息后即可）"
        return out
    f, quota = best
    rows = []
    for k, label in (("five_hour", "5小时"), ("seven_day", "7天")):
        v = quota.get(k)
        if isinstance(v, dict) and num(v.get("used_percent")) is not None:
            rows.append((k, label, num(v["used_percent"]), num(v.get("resets_at"))))
    for it in quota.get("list_raw") or []:
        kind = it.get("kind")
        if kind in ("five_hour", "seven_day") and not any(r[0] == kind for r in rows):
            rows.append((kind, "5小时" if kind == "five_hour" else "7天",
                         num(it.get("percentUsed")), iso_to_epoch(it.get("resetsAt"))))
    for k, label, pct, resets in rows:
        out["windows"].append({
            "key": k, "label": label, "used_percent": pct,
            "window_seconds": 18000 if k == "five_hour" else 604800,
            "resets_at": int(resets) if resets else None,
        })
    hint = num(quota.get("at"))
    out["captured_at"] = int(hint / 1000) if hint and hint > 1e12 else int(os.path.getmtime(f))
    out["ok"] = bool(out["windows"])
    if not out["ok"]:
        out["error"] = "额度快照里没有可用窗口"
    return out


def src_antigravity(card):
    """Google Antigravity：ContextMeter 的 accounts_v1.json。可按池过滤。"""
    out = {"ok": False, "windows": []}
    p = os.path.join(H, "AppData", "Local", "AntigravityContextMeter", "accounts_v1.json")
    if not os.path.isfile(p):
        out["error"] = "没装 Antigravity ContextMeter"
        return out
    try:
        j = json.load(open(p, encoding="utf-8"))
    except (OSError, ValueError) as e:
        out["error"] = "读不了 accounts_v1.json: %s" % e
        return out
    email = j.get("activeAccountEmail")
    if not email:
        out["error"] = "没有活动账号"
        return out
    qs = ((j.get("accounts") or {}).get(email) or {}).get("quotaSnapshot") or {}
    out["account"] = email
    out["plan"] = qs.get("planTierName") or ""
    want = (card.get("pool") or "").lower()
    pools = qs.get("pools") or []
    pool = None
    if want:
        for p_ in pools:
            if want in (p_.get("title") or "").lower():
                pool = p_
                break
    if pool is None:
        pool = pools[0] if pools else None
    if pool is None:
        out["error"] = "没有可用的额度池"
        return out
    out["pool"] = pool.get("title")
    for b in pool.get("buckets") or []:
        rf = num(b.get("remainingFraction"))
        if rf is None:
            continue
        used = (1.0 - rf) * 100.0
        wk = (b.get("windowKey") or "").lower()
        ws = b.get("windowShort") or ""
        if wk in ("five_hour", "5h") or ws.startswith("5"):
            k, label, sec = "five_hour", "5小时", 18000
        elif wk in ("seven_day", "7d") or ws.startswith("7"):
            k, label, sec = "seven_day", "7天", 604800
        else:
            k, label, sec = (wk or "window"), (ws or wk or "窗口"), None
        ra = num(b.get("resetAtMs"))
        out["windows"].append({
            "key": k, "label": label,
            "used_percent": round(max(0.0, min(100.0, used)), 2),
            "window_seconds": sec,
            "resets_at": int(ra / 1000) if ra else None,
        })
    fa = num(qs.get("fetchedAtMs"))
    out["captured_at"] = int(fa / 1000) if fa else NOW
    out["ok"] = bool(out["windows"])
    if not out["ok"]:
        out["error"] = "池里没有窗口"
    return out


def _dig(obj, path, default=None):
    if not path:
        return default
    cur = obj
    for seg in str(path).split("."):
        if isinstance(cur, dict):
            cur = cur.get(seg)
        elif isinstance(cur, list):
            try:
                cur = cur[int(seg)]
            except (ValueError, IndexError):
                return default
        else:
            return default
        if cur is None:
            return default
    return cur


def src_http_json(card):
    """自定义 HTTP 接口：用 jsonPath 映射到统一结构。"""
    out = {"ok": False, "windows": []}
    h = card.get("http") or {}
    url = h.get("url")
    if not url:
        out["error"] = "http.url 没配"
        return out
    headers = {"Accept": "application/json",
               "User-Agent": "QuotaCard/1.0"}
    headers.update({str(k): str(v) for k, v in (h.get("headers") or {}).items()})
    req = urllib.request.Request(url, headers=headers, method=(h.get("method") or "GET").upper())
    if h.get("body"):
        req.data = json.dumps(h["body"], ensure_ascii=False).encode("utf-8")
        req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=int(h.get("timeout") or 25)) as r:
            payload = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        out["error"] = "HTTP %s" % e.code
        return out
    except Exception as e:
        out["error"] = "%s: %s" % (type(e).__name__, e)
        return out

    jp = h.get("jsonPath") or {}
    out["plan"] = str(_dig(payload, jp.get("plan"), "") or "")
    wins = _dig(payload, jp.get("windows"), None)
    if not isinstance(wins, list):
        out["error"] = "jsonPath.windows 没取到数组"
        return out
    for w in wins:
        if not isinstance(w, dict):
            continue
        used = num(_dig(w, jp.get("used")))
        limit = num(_dig(w, jp.get("limit")))
        pct = None
        if used is not None and limit:
            pct = used / limit * 100.0
        elif used is not None:
            pct = used
        dur = num(_dig(w, jp.get("duration")))
        k, label = pick_win(dur)
        if not k:
            k = str(_dig(w, jp.get("kind"), "") or "window")
            label = str(_dig(w, jp.get("label"), "") or k)
        resets = _dig(w, jp.get("resetsAt"))
        resets_epoch = num(resets) if isinstance(resets, (int, float)) else iso_to_epoch(resets)
        out["windows"].append({
            "key": k, "label": label,
            "used_percent": None if pct is None else round(pct, 2),
            "window_seconds": int(dur) if dur else None,
            "resets_at": int(resets_epoch) if resets_epoch else None,
        })
    out["captured_at"] = NOW
    out["ok"] = bool(out["windows"])
    if not out["ok"]:
        out["error"] = "接口没返回窗口"
    return out


def src_manual(card):
    """手动填写：直接从配置里读 windows。"""
    out = {"ok": False, "windows": [], "captured_at": NOW}
    for w in card.get("windows") or []:
        dur = num(w.get("window_seconds"))
        k, label = pick_win(dur)
        out["windows"].append({
            "key": k or w.get("key") or "window",
            "label": label or w.get("label") or "窗口",
            "used_percent": num(w.get("used_percent")),
            "window_seconds": int(dur) if dur else None,
            "resets_at": num(w.get("resets_at")),
        })
    out["ok"] = bool(out["windows"])
    if not out["ok"]:
        out["error"] = "配置里没有 windows"
    return out


SOURCES = {
    "codex": src_codex,
    "claude-store": src_claude_store,
    "antigravity": src_antigravity,
    "http-json": src_http_json,
    "manual": src_manual,
}


# ══════════════════════════════════════════════════════════
def build(cfg):
    provs = []
    for card in cfg.get("cards") or []:
        cid = card.get("id") or "unknown"
        fn = SOURCES.get(card.get("source") or "")
        if fn is None:
            provs.append({"id": cid, "name": card.get("title") or cid,
                          "vendor": card.get("vendor") or "", "ok": False,
                          "windows": [], "error": "未知数据源: %s" % card.get("source")})
            continue
        try:
            p = fn(card)
        except Exception as e:
            p = {"ok": False, "windows": [], "error": "%s: %s" % (type(e).__name__, e)}
        p["id"] = cid
        p["name"] = card.get("title") or cid
        p["vendor"] = card.get("vendor") or ""
        p.setdefault("captured_at", NOW)
        provs.append(p)
    return {
        "schema": 1,
        "generated_at": NOW,
        "device": os.environ.get("COMPUTERNAME", "pc"),
        "providers": provs,
    }


def post(cfg, snap):
    s = cfg.get("server") or {}
    url = (s.get("url") or "").rstrip("/")
    token = s.get("token") or ""
    if not url or not token or token == "CHANGE_ME":
        return False, "server.url / server.token 没配好"
    if not url.endswith("/api/v1/ingest"):
        url += "/api/v1/ingest"
    body = json.dumps(snap, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    req = urllib.request.Request(url, data=body, method="POST", headers={
        "Content-Type": "application/json; charset=utf-8",
        "X-Quota-Token": token,
        "User-Agent": "QuotaCard/1.0",
    })
    try:
        with urllib.request.urlopen(req, timeout=25) as r:
            d = json.loads(r.read().decode("utf-8"))
        return bool(d.get("ok")), d
    except urllib.error.HTTPError as e:
        return False, "HTTP %s %s" % (e.code, e.read()[:200].decode("utf-8", "replace"))
    except Exception as e:
        return False, "%s: %s" % (type(e).__name__, e)


def _bar(pct, w=18):
    if pct is None:
        return "[" + "." * w + "]"
    f = int(round(max(0.0, min(100.0, pct)) / 100 * w))
    return "[" + "#" * f + "." * (w - f) + "]"


def _left(sec):
    if sec is None:
        return "—"
    d = sec - NOW
    if d <= 0:
        return "已重置"
    return "%dd%02dh%02dm" % (d // 86400, d % 86400 // 3600, d % 3600 // 60)


def report(snap):
    print("=" * 74)
    print("  QuotaCard 采集   %s   设备 %s" % (
        time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(snap["generated_at"])), snap["device"]))
    print("=" * 74)
    for p in snap["providers"]:
        print("\n[%s] %s  %s%s" % ("OK " if p.get("ok") else "ERR",
                                   p.get("name"), p.get("vendor") or "",
                                   ("  · " + p["plan"]) if p.get("plan") else ""))
        if p.get("account"):
            print("      账号 %s" % p["account"])
        if p.get("pool"):
            print("      池   %s" % p["pool"])
        if p.get("error"):
            print("      错误 %s" % p["error"])
        for w in p.get("windows") or []:
            print("      %-6s %5.1f%% %s  重置 %s  剩 %s" % (
                w["label"], w.get("used_percent") or 0, _bar(w.get("used_percent")),
                time.strftime("%m-%d %H:%M", time.localtime(w["resets_at"])) if w.get("resets_at") else "—",
                _left(w.get("resets_at"))))
    print("\n" + "=" * 74)


def main():
    args = sys.argv[1:]
    cfg_path = None
    if "-c" in args:
        i = args.index("-c")
        if i + 1 < len(args):
            cfg_path = args[i + 1]
    cfg, used = load_config(cfg_path)
    snap = build(cfg)
    if "--json" in args:
        print(json.dumps(snap, ensure_ascii=False, indent=2))
        return 0
    if "--dry" in args:
        print("配置: %s\n" % used)
        report(snap)
        return 0
    ok, info = post(cfg, snap)
    report(snap)
    print("上报: %s  %s" % ("成功" if ok else "失败", info))
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())