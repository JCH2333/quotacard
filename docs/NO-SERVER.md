# 不用服务器

如果只在局域网用（手机和电脑同一个 WiFi），可以跳过服务器，
让手机直连电脑。

## 做法

### 1. 电脑上起一个最小 HTTP 服务

`collector/local_server.py` 会把采集结果放在内存里，直接给手机读：

```bash
python collector/local_server.py
# listening on 0.0.0.0:8460
```

它会每 5 分钟自己采集一次（相当于把计划任务搬进这个进程里）。

### 2. 手机配置

```json
{
  "server": {
    "url": "http://192.168.1.10:8460",
    "token": "随便设一个"
  }
}
```

把 `192.168.1.10` 换成电脑的局域网 IP（`ipconfig` 看）。

### 3. 放行防火墙

```powershell
New-NetFirewallRule -DisplayName "QuotaCard" -Direction Inbound -Protocol TCP -LocalPort 8460 -Action Allow -Profile Private
```

---

## 代价

- **出门看不了**。手机不在同一个 WiFi 就一直是旧数据
- 电脑关机 / 睡眠时也没有数据
- 倒计时依然准确（基于绝对时间戳），只是百分比不更新

如果你经常在外面想看，还是用服务器方案吧 —— 一台最便宜的 VPS 就够，
中枢内存占用约 15 MB。
