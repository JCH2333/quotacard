#!/usr/bin/env bash
# QuotaCard 服务端一键安装（Linux + systemd）
set -e
ROOT="${1:-/srv/quotacard}"
HERE="$(cd "$(dirname "$0")" && pwd)"
SRC="$(dirname "$HERE")"

[ "$(id -u)" = "0" ] || { echo "请用 root 运行"; exit 1; }

echo "[1/4] 建目录 $ROOT"
mkdir -p "$ROOT/bin" "$ROOT/data"

echo "[2/4] 复制程序"
cp "$SRC/server/quota_hub.py" "$ROOT/bin/"

echo "[3/4] 生成令牌"
if [ ! -f "$ROOT/token.txt" ]; then
  python3 -c "import secrets;print(secrets.token_urlsafe(32))" > "$ROOT/token.txt"
  chmod 600 "$ROOT/token.txt"
  echo "  新令牌: $(cat "$ROOT/token.txt")"
else
  echo "  已存在，保留"
fi

echo "[4/4] 装 systemd 单元"
sed "s|/srv/quotacard|$ROOT|g" "$SRC/server/quotacard.service" > /etc/systemd/system/quotacard.service
systemctl daemon-reload
systemctl enable --now quotacard
sleep 1
systemctl --no-pager status quotacard | head -12

echo
echo "验证: curl http://127.0.0.1:8460/healthz"
echo "nginx 片段见 server/nginx-quota.inc"