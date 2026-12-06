# -*- coding: utf-8 -*-
"""
计划任务入口（静默运行）
================================================================
用 pythonw.exe 调这个文件，不会有控制台窗口。

  pythonw.exe run.py

它只做三件事：定位 config.json、采集、上报，然后退出。
日志写到同目录的 run.log（只保留最后 200 行）。
"""
import os
import sys
import traceback
import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(HERE, "run.log")


def log(msg):
    try:
        lines = []
        if os.path.isfile(LOG):
            with open(LOG, encoding="utf-8", errors="replace") as f:
                lines = f.readlines()[-199:]
        lines.append("%s %s\n" % (
            datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"), msg))
        with open(LOG, "w", encoding="utf-8") as f:
            f.writelines(lines)
    except Exception:
        pass


def main():
    try:
        sys.path.insert(0, HERE)
        import collect
        cfg, used = collect.load_config()
        snap = collect.build(cfg)
        ok, info = collect.post(cfg, snap)
        if ok:
            good = sum(1 for p in snap["providers"] if p.get("ok"))
            log("ok %d/%d providers" % (good, len(snap["providers"])))
            return 0
        log("fail %s" % info)
        return 1
    except Exception:
        log("error %s" % traceback.format_exc().replace("\n", " | ")[:600])
        return 2


if __name__ == "__main__":
    sys.exit(main())
