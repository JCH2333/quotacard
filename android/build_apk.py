# -*- coding: utf-8 -*-
"""
无 Gradle 手工构建 APK
==========================================================
  aapt2 compile/link  →  资源 + R.java + 清单
  javac               →  class
  d8                  →  dex
  zip                 →  组装
  zipalign + apksigner → 对齐签名

用法
----------------------------------------------------------
  python build_apk.py              # 完整构建
  python build_apk.py --debug      # 打调试信息
  python build_apk.py --no-sign    # 只出未签名包

依赖
----------------------------------------------------------
  * JDK 17+
  * Android SDK：platforms;android-35、build-tools;35.0.0
    （sdkmanager 装即可，不用 Android Studio）
"""
import os
import re
import sys
import shutil
import subprocess
from pathlib import Path

if sys.stdout is not None:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

PROJ_SRC = Path(__file__).resolve().parent
ROOT = PROJ_SRC.parent

# ── 构建目录必须全 ASCII ────────────────────────────────
# aapt2 在 Windows 上按 ANSI 解析路径，中文目录会失败。
# 所以把工程复制到用户目录下的 ASCII 路径再构建。
ASCII_ROOT = Path(os.environ.get("QUOTACARD_BUILD_DIR",
                                 str(Path.home() / "quotacard-build")))

SDK = Path(os.environ.get("ANDROID_SDK_ROOT")
           or os.environ.get("ANDROID_HOME")
           or r"F:\AndroidSdk")
BT = SDK / "build-tools" / os.environ.get("BT_VERSION", "35.0.0")
PLATFORM = SDK / "platforms" / os.environ.get("PLATFORM_VERSION", "android-35") / "android.jar"
JDK = Path(os.environ.get("JAVA_HOME") or r"C:\Program Files\Java\jdk-17")

VERSION_CODE = os.environ.get("VERSION_CODE", "1")
VERSION_NAME = os.environ.get("VERSION_NAME", "1.0.0")
KS = ROOT / "release.keystore"          # .gitignore 里排除
KS_PASS = os.environ.get("KS_PASS", "")
KS_ALIAS = os.environ.get("KS_ALIAS", "quotacard")


def run(cmd):
    r = subprocess.run([str(c) for c in cmd], capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    if r.returncode != 0:
        print("命令失败:", " ".join(str(c) for c in cmd))
        if r.stdout.strip():
            print(r.stdout[-3000:])
        if r.stderr.strip():
            print(r.stderr[-3000:])
        sys.exit(1)
    return r


def tool(name):
    for ext in (".exe", ".bat", ""):
        p = BT / (name + ext)
        if p.exists():
            return p
    print("缺工具:", BT / name)
    print("装一下: sdkmanager \"build-tools;35.0.0\"")
    sys.exit(1)


def main():
    global KS_PASS
    args = sys.argv[1:]
    debug = "--debug" in args
    sign = "--no-sign" not in args

    if not PLATFORM.exists():
        print("缺 android.jar:", PLATFORM)
        print("装一下: sdkmanager \"platforms;android-35\"")
        sys.exit(1)

    # 复制到 ASCII 路径
    PROJ = ASCII_ROOT
    if PROJ.exists():
        shutil.rmtree(PROJ, ignore_errors=True)
    PROJ.mkdir(parents=True, exist_ok=True)
    for item in ("src", "res"):
        shutil.copytree(PROJ_SRC / item, PROJ / item)
    shutil.copy2(PROJ_SRC / "AndroidManifest.xml", PROJ / "AndroidManifest.xml")

    SRC = PROJ / "src"
    RES = PROJ / "res"
    MANIFEST = PROJ / "AndroidManifest.xml"
    OUT = PROJ / "_build"

    for d in ("res", "_gen", "_classes", "_dex"):
        p = OUT / d
        if p.exists():
            shutil.rmtree(p, ignore_errors=True)
        p.mkdir(parents=True, exist_ok=True)

    apk_unsigned = OUT / "app-unsigned.apk"
    apk_aligned = OUT / "app-aligned.apk"
    apk_final = OUT / "quotacard.apk"
    for f in (apk_unsigned, apk_aligned, apk_final):
        if f.exists():
            f.unlink()

    print("[1/6] aapt2 compile")
    flat = OUT / "res"
    run([tool("aapt2"), "compile", "--dir", RES, "-o", flat])

    print("[2/6] aapt2 link")
    gen = OUT / "_gen"
    flats = sorted(str(p) for p in flat.rglob("*.flat"))
    if not flats:
        print("aapt2 compile 没有产出 .flat")
        sys.exit(1)
    run([tool("aapt2"), "link",
         "-o", apk_unsigned, "-I", PLATFORM,
         "--manifest", MANIFEST, "--java", gen,
         "--min-sdk-version", "26", "--target-sdk-version", "35",
         "--version-code", VERSION_CODE, "--version-name", VERSION_NAME,
         "--auto-add-overlay"] + flats)

    print("[3/6] javac")
    java_files = sorted(str(p) for p in SRC.rglob("*.java"))
    java_files += sorted(str(p) for p in gen.rglob("*.java"))
    classes = OUT / "_classes"
    opts = ["-encoding", "UTF-8", "-source", "8", "-target", "8",
            "-bootclasspath", PLATFORM, "-classpath", PLATFORM,
            "-d", classes, "-nowarn", "-Xlint:none"]
    if not debug:
        opts.insert(2, "-g:none")
    run([JDK / "bin" / "javac"] + opts + java_files)

    print("[4/6] d8")
    class_files = sorted(str(p) for p in classes.rglob("*.class"))
    dex_dir = OUT / "_dex"
    d8opts = ["--min-api", "26", "--lib", PLATFORM, "--output", dex_dir]
    if not debug:
        d8opts.insert(0, "--release")
    run([tool("d8")] + d8opts + class_files)

    print("[5/6] 组装")
    run([JDK / "bin" / "jar", "uf", apk_unsigned, "-C", dex_dir, "classes.dex"])

    if not sign:
        dest = Path(__file__).resolve().parent / "quotacard-unsigned.apk"
        shutil.copy2(apk_unsigned, dest)
        print("\n未签名包: %s" % dest)
        return 0

    print("[6/6] zipalign + apksigner")
    if not KS.exists():
        pw = KS_PASS or "quotacard"
        print("  生成密钥库: %s (密码 %s)" % (KS.name, pw))
        run([JDK / "bin" / "keytool", "-genkeypair",
             "-keystore", KS, "-alias", KS_ALIAS,
             "-keyalg", "RSA", "-keysize", "2048", "-validity", "10000",
             "-storepass", pw, "-keypass", pw,
             "-dname", "CN=QuotaCard, OU=Personal, O=QuotaCard, C=CN"])
        KS_PASS = pw
    if not KS_PASS:
        print("密钥库已存在但没设 KS_PASS 环境变量，无法签名。")
        print("  export KS_PASS=你的密码   （PowerShell: $env:KS_PASS='xxx'）")
        sys.exit(1)

    run([tool("zipalign"), "-p", "-f", "4", apk_unsigned, apk_aligned])
    run([tool("apksigner"), "sign",
         "--ks", KS, "--ks-key-alias", KS_ALIAS,
         "--ks-pass", "pass:" + KS_PASS, "--key-pass", "pass:" + KS_PASS,
         "--v1-signing-enabled", "true", "--v2-signing-enabled", "true",
         "--out", apk_final, apk_aligned])
    run([tool("apksigner"), "verify", "--print-certs", apk_final])

    dest = Path(__file__).resolve().parent / "quotacard.apk"
    shutil.copy2(apk_final, dest)
    size = dest.stat().st_size
    print("\nOK  %s  %.0f KB" % (dest, size / 1024))
    return 0


if __name__ == "__main__":
    sys.exit(main())
