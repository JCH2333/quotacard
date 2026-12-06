#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
quotacard —— 一条命令行管两边
================================================================
  quotacard collect              采集并上报（电脑端）
  quotacard push [--path FILE]   把配置推到手机
  quotacard refresh              让手机立刻刷新
  quotacard dump                 读回手机当前配置和快照
  quotacard shots                手机截图到当前目录
  quotacard install [APK]        安装/更新手机上的 App
  quotacard status               两边状态一览

依赖：adb 在 PATH 里（或设 ADB=/path/to/adb）
"""
import os
import sys
import json
import time
import shutil
import tempfile
import subprocess
import argparse

if sys.stdout is not None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PKG = "online.jianchihu.quotacard"
ACT = "online.jianchihu.quotacard."
COMP = PKG + "/.CmdBridge"
APK = os.path.join(ROOT, "android", "quotacard.apk")

ADB = os.environ.get("ADB") or "adb"


def sh(cmd, check=False, capture=True):
    r = subprocess.run(cmd, shell=isinstance(cmd, str),
                       capture_output=capture, text=True,
                       encoding="utf-8", errors="replace")
    if check and r.returncode != 0:
        sys.stderr.write(r.stdout or "")
        sys.stderr.write(r.stderr or "")
        sys.exit(r.returncode)
    return r


def adb(*args, check=False):
    return sh([ADB] + list(args), check=check)


def device_ok():
    r = adb("devices")
    lines = [l for l in (r.stdout or "").splitlines() if "\tdevice" in l]
    return lines[0].split("\t")[0] if lines else None


def need_device():
    d = device_ok()
    if not d:
        sys.stderr.write("没有连接的设备。先插上 USB 并允许调试。\n")
        sys.exit(1)
    return d


def ext_dir():
    """应用外部私有目录，adb push 到这里不需要存储权限。"""
    return "/storage/emulated/0/Android/data/%s/files" % PKG


def broadcast(action, *extras):
    cmd = ["shell", "am", "broadcast", "-a", ACT + action, "-n", COMP]
    cmd += list(extras)
    r = adb(*cmd)
    return "result=0" in (r.stdout or "") or r.returncode == 0


# ══════════════════════════════════════════════════════════
def cmd_collect(a):
    sys.path.insert(0, os.path.join(ROOT, "collector"))
    import collect
    cfg, used = collect.load_config(a.config)
    snap = collect.build(cfg)
    if a.dry:
        print("配置:", used)
        collect.report(snap)
        return 0
    ok, info = collect.post(cfg, snap)
    collect.report(snap)
    print("上报:", "成功" if ok else "失败", info)
    return 0 if ok else 1


def cmd_push(a):
    need_device()
    src = a.path or os.path.join(ROOT, "config.json")
    if not os.path.isfile(src):
        sys.stderr.write("找不到配置: %s\n" % src)
        return 2
    text = open(src, encoding="utf-8").read()
    try:
        json.loads(text)
    except Exception as e:
        sys.stderr.write("配置不是合法 JSON: %s\n" % e)
        return 2

    need_device()
    ext = ext_dir()
    adb("shell", "mkdir", "-p", ext)
    r = adb("push", src, ext + "/config.json")
    if r.returncode != 0:
        sys.stderr.write("push 失败\n")
        return 3

    if not broadcast("IMPORT_CONFIG"):
        sys.stderr.write("广播失败\n")
        return 4
    time.sleep(4)
    log = adb("logcat", "-d", "-s", "QuotaCard").stdout or ""
    hit = None
    for line in log.splitlines():
        if "IMPORT_CONFIG" in line:
            hit = line
    if hit:
        print(hit.split("QuotaCard: ")[-1].strip())
        return 0 if "ok from" in hit else 5
    print("已推送（没有回执，但多半成功了 —— 用 dump 确认）")
    return 0


def cmd_refresh(a):
    need_device()
    if not broadcast("REFRESH"):
        sys.stderr.write("广播失败\n")
        return 2
    time.sleep(3)
    log = adb("logcat", "-d", "-s", "QuotaCard").stdout or ""
    hit = [l for l in log.splitlines() if "HTTP" in l or "fetch" in l]
    for l in hit[-4:]:
        print(l.split("QuotaCard: ")[-1].strip())
    print("已刷新")
    return 0


def cmd_dump(a):
    need_device()
    if not broadcast("DUMP_CONFIG"):
        sys.stderr.write("广播失败\n")
        return 2
    time.sleep(3)
    # adb 在 Windows 上按 ANSI 解析路径，含中文的目标会失败 → 先拉到 ASCII 临时目录
    ext = ext_dir()
    tmpdir = tempfile.mkdtemp(prefix="quotacard-")
    tmp = os.path.join(tmpdir, "dump.json")
    try:
        r = adb("pull", ext + "/dump.json", tmp)
        if r.returncode != 0:
            sys.stderr.write("拉取失败。确认 App 装的是最新版。\n")
            sys.stderr.write((r.stderr or "")[-300:])
            return 3
        with open(tmp, encoding="utf-8") as f:
            text = f.read()
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)

    # 同时在项目里留一份，方便人工查看
    keep = os.path.join(ROOT, "_archive", "dump.json")
    try:
        os.makedirs(os.path.dirname(keep), exist_ok=True)
        with open(keep, "w", encoding="utf-8") as f:
            f.write(text)
    except OSError:
        pass

    try:
        d = json.loads(text)
    except Exception as e:
        sys.stderr.write("dump.json 解析失败: %s\n" % e)
        return 4

    if a.json:
        print(json.dumps(d, ensure_ascii=False, indent=2))
        return 0

    print("=" * 62)
    print("手机上的配置")
    print("=" * 62)
    print(json.dumps(d.get("config"), ensure_ascii=False, indent=2)
          if d.get("config") else (d.get("config_raw") or "(空)"))

    snap = d.get("snapshot")
    if snap:
        print()
        print("=" * 62)
        print("最新快照  (age %s 秒)" % snap.get("age_seconds"))
        print("=" * 62)
        for p in snap.get("providers") or []:
            print("[%s] %s" % ("OK " if p.get("ok") else "ERR",
                               p.get("name") or p.get("id")))
            for w in p.get("windows") or []:
                rem = w.get("remaining_seconds")
                if rem is None:
                    left = "—"
                elif rem <= 0:
                    left = "已重置"
                elif rem >= 86400:
                    left = "%.1fd" % (rem / 86400)
                else:
                    left = "%.1fh" % (rem / 3600)
                print("      %-8s %5.1f%%  剩 %s" % (
                    w.get("label"), w.get("used_percent") or 0, left))
            if p.get("error"):
                print("      " + p["error"])
    if d.get("error"):
        print()
        print("错误:", d["error"])
    return 0


def cmd_shots(a):
    need_device()
    out = os.path.abspath(a.out or ".")
    os.makedirs(out, exist_ok=True)
    name = "shot-%s.png" % time.strftime("%Y%m%d-%H%M%S")
    tmpdir = tempfile.mkdtemp(prefix="quotacard-")
    tmp = os.path.join(tmpdir, "s.png")
    try:
        adb("shell", "screencap", "-p", "/data/local/tmp/_qc.png")
        r = adb("pull", "/data/local/tmp/_qc.png", tmp)
        if r.returncode != 0:
            sys.stderr.write("截图失败\n")
            return 2
        dest = os.path.join(out, name)
        shutil.copy2(tmp, dest)
        print(dest)
        return 0
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


def cmd_install(a):
    need_device()
    apk = a.apk or APK
    if not os.path.isfile(apk):
        sys.stderr.write("找不到 APK: %s\n先跑 python android/build_apk.py\n" % apk)
        return 2
    adb("push", apk, "/data/local/tmp/_qc.apk", check=True)
    r = adb("shell", "pm", "install", "-r", "-t", "-d", "/data/local/tmp/_qc.apk")
    out = (r.stdout or "") + (r.stderr or "")
    if "Success" in out:
        print("已安装")
        return 0
    sys.stderr.write(out[-600:])
    return 3


def cmd_status(a):
    print("=" * 60)
    d = device_ok()
    print("设备    :", d or "未连接")
    src = os.path.join(ROOT, "config.json")
    print("本地配置:", "有" if os.path.isfile(src) else "缺（复制 config.example.json）")
    if d:
        r = adb("shell", "dumpsys", "appwidget")
        n = (r.stdout or "").count(PKG)
        print("小组件  :", "已放置" if n else "还没添加到桌面")
        r2 = adb("shell", "pm", "list", "packages", PKG)
        print("已安装  :", "是" if PKG in (r2.stdout or "") else "否")
    print("=" * 60)
    if os.path.isfile(src):
        try:
            cfg = json.load(open(src, encoding="utf-8"))
            print("服务器  :", cfg.get("server", {}).get("url"))
            print("卡片    :", len(cfg.get("cards") or []), "张")
            for c in cfg.get("cards") or []:
                print("  - %-12s %s" % (c.get("id"), c.get("theme")))
        except Exception as e:
            print("配置读不了:", e)
    return 0


def main():
    ap = argparse.ArgumentParser(prog="quotacard", description="QuotaCard 命令行")
    sub = ap.add_subparsers(dest="cmd")

    p = sub.add_parser("collect", help="采集并上报")
    p.add_argument("-c", "--config")
    p.add_argument("--dry", action="store_true")
    p.set_defaults(fn=cmd_collect)

    p = sub.add_parser("push", help="把配置推到手机")
    p.add_argument("--path")
    p.set_defaults(fn=cmd_push)

    sub.add_parser("refresh", help="让手机刷新").set_defaults(fn=cmd_refresh)

    p = sub.add_parser("dump", help="读回手机配置与快照")
    p.add_argument("--json", action="store_true")
    p.set_defaults(fn=cmd_dump)

    p = sub.add_parser("shots", help="手机截图")
    p.add_argument("--out")
    p.set_defaults(fn=cmd_shots)

    p = sub.add_parser("install", help="安装/更新 App")
    p.add_argument("apk", nargs="?")
    p.set_defaults(fn=cmd_install)

    sub.add_parser("status", help="状态一览").set_defaults(fn=cmd_status)

    a = ap.parse_args()
    if not getattr(a, "fn", None):
        ap.print_help()
        return 1
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())