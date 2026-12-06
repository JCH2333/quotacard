# QuotaCard 中枢反向代理片段
# 放进你的 server { } 块里，然后 nginx -t && systemctl reload nginx
#
#   location /quota/ { ... }
#
# 手机端 config 里填 https://你的域名/quota

location /quota/ {
    proxy_pass http://127.0.0.1:8460/;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_read_timeout 30s;
    add_header Cache-Control "no-store" always;
}
