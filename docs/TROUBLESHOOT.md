# 排障

## 卡片一直「未连接服务器」

按顺序排查四件事。

### 1. 服务器地址填了吗

打开 App，看配置里的 `server.url`。默认值是 `https://your-server.example.com/quota`，
没改过就会一直连不上。

```json
{ "server": { "url": "https://你的域名/quota", "token": "你的令牌" } }
```

用命令行确认：

```bash
python cli/quotacard.py dump
```

### 2. 令牌对不对

服务端的令牌在 `/srv/quotacard/token.txt`。两边要完全一致。

直接测：

```bash
curl -s "https://你的域名/quota/api/v1/snapshot?token=你的令牌"
```

返回 `{"ok":false,"error":"bad token"}` 就是令牌错了。

### 3. 手机能不能连到这个域名

```bash
adb shell curl -s -m 8 -o /dev/null -w '%{http_code}\n' https://你的域名/quota/healthz
```

返回 `200` 就没问题。如果超时或者返回别的，往下看第 4 条。

### 4. ⚠️ 手机开了代理（最常见）

如果你在手机上装了 Clash / Surge / v2ray 之类的工具，
它们的 **fake-ip** 模式会把域名解析成一个假地址（通常 `198.18.x.x` 或 `127.x.x.x`），
然后 Java 的网络请求就连到这个假地址上超时。

**典型症状**（`adb logcat -s QuotaCard`）：

```
E QuotaCard: SocketTimeoutException: failed to connect to /127.85.23.181 (port 37155)
```

那个 `127.85.23.181` 不是你的服务器，是代理软件的劫持端口。

**解法一：把域名加进直连列表（推荐）**

在 Clash 配置的 `rules:` **最前面**加：

```yaml
rules:
- DOMAIN-SUFFIX,你的域名.com,DIRECT
```

**解法二：把域名加进 fake-ip-filter**

在 `dns:` 段里：

```yaml
dns:
  fake-ip-filter:
  - '+.你的域名.com'
```

两种都加更保险。改完必须**在 Clash 里重新载入配置**（切换一次订阅或点刷新），
否则改的是磁盘文件、跑的还是内存里的旧配置。

验证是否生效：

```bash
adb shell ping -c 1 你的域名.com
```

应该解析出你的真实服务器 IP，而不是 `198.18.x.x` 或 `127.x.x.x`。

**解法三：干脆不用代理**

Clash 里把本应用设为「绕过」——大部分代理工具都有分应用设置。

---

## 卡片显示了但数字不动

### 电脑端没在采集

```bash
python collector/collect.py --dry
```

看是不是每家都打勾。某家失败会显示原因。

### 计划任务没在跑

Windows：

```powershell
schtasks /Query /TN QuotaCard /FO LIST /V
```

看 `Last Run Time` 和 `Last Result`（0 是成功）。

日志在 `collector/run.log`，只保留最后 200 行。

### 服务端没收到

```bash
curl -s https://你的域名/quota/healthz
```

`age_seconds` 就是距离上次上报的秒数。超过 600 说明采集没在跑。

---

## 某一家显示「暂无数据」

| 卡片 | 原因 |
|---|---|
| GPT | 没用过 Codex CLI，或 `~/.codex/sessions` 里没有记录 |
| Claude | 没装用量条插件，或装了但还没发过消息 |
| Gemini | 没装 Antigravity，或 `pool` 名字写错 |
| 自定义 | 接口挂了、cookie 过期、`jsonPath` 映射错 |

逐家测：

```bash
python collector/collect.py --dry
```

---

## 时间不对

卡片上的「还剩多久」是用**服务器时间**算的（快照里的 `server_time`），
所以手机与服务器有时差也没关系。

但如果服务器本身时钟不准，倒计时就会偏。检查：

```bash
ssh root@你的服务器 date
```

装个 NTP：

```bash
timedatectl set-ntp true
```

---

## 卡片布局乱了 / 只显示一半

小组件高度不够。长按卡片 → 编辑 → 往下拉大。

不同启动器对小部件最小高度的解释不一样，有的会吃掉一部分。

---

## 命令行排障

```bash
python cli/quotacard.py status      # 两边状态一览
python cli/quotacard.py dump        # 读回手机配置和快照
adb logcat -s QuotaCard             # 实时日志
```

日志里这几个关键字有用：

| 关键字 | 含义 |
|---|---|
| `GET https://...` | 正在请求 |
| `HTTP 200` | 成功 |
| `HTTP 401` | 令牌错 |
| `SocketTimeoutException` | 连不上（多半是代理） |
| `UnknownHostException` | DNS 解析失败（同样是代理） |
