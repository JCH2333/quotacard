# 接入自定义订阅

本文教你把自己的订阅服务（OpenDesign、公司内部 AI、任何有额度概念的服务）
接进 QuotaCard。

分两种情况：

- **A. 服务有 HTTP 接口** → 用 `http-json`，只改配置
- **B. 服务只有本地文件 / 客户端** → 写个 Python 数据源，10 行

---

## A. 有 HTTP 接口：只改配置

### 第 1 步：找到额度接口

打开浏览器开发者工具（F12）→ Network，在订阅页面上刷新，
找出返回额度的那个请求。通常是：

```
/api/.../billing/coding-plan-usage
/api/.../subscription/quota
/api/.../usage
```

判断标准：**响应 JSON 里有"已用/总量"或"百分比"和"重置时间"**。

### 第 2 步：抄下请求头

最关键的是 `Cookie` 或 `Authorization`。右键请求 → Copy as cURL，
从中取出。

> ⚠️ 这些是凭据。`config.json` 不要提交到 git（仓库已自带 .gitignore）。

### 第 3 步：看懂响应结构

假设接口返回：

```json
{
  "tier": "pro",
  "windows": [
    {
      "durationSeconds": 18000,
      "usedCredits": 666,
      "limitCredits": 50000,
      "resetsAt": "2026-12-06T01:13:44Z"
    },
    {
      "durationSeconds": 604800,
      "usedCredits": 45801,
      "limitCredits": 150000,
      "resetsAt": "2026-12-09T13:13:44Z"
    }
  ]
}
```

你要填的 `jsonPath` 就是**字段路径**：

| 目标 | 用哪个字段 |
|---|---|
| `windows` | `windows`（数组本身） |
| `used` | `usedCredits` |
| `limit` | `limitCredits` |
| `resetsAt` | `resetsAt` |
| `duration` | `durationSeconds` |
| `plan` | `tier` |

### 第 4 步：写进配置

```json
{
  "id": "opendesign",
  "title": "OpenDesign",
  "vendor": "自建",
  "source": "http-json",
  "logo": "deepseek",
  "theme": "green",
  "showFiveHour": true,
  "http": {
    "url": "https://api.example.com/api/v1/workspaces/WS_ID/billing/coding-plan-usage",
    "method": "GET",
    "headers": {
      "Cookie": "SESSION=abc123...",
      "User-Agent": "Mozilla/5.0"
    },
    "timeout": 25,
    "jsonPath": {
      "windows": "windows",
      "used": "usedCredits",
      "limit": "limitCredits",
      "resetsAt": "resetsAt",
      "duration": "durationSeconds",
      "plan": "tier"
    }
  }
}
```

### 第 5 步：验证

```bash
python collector/collect.py --dry
```

看到你的服务打勾就成。然后改手机上的配置，点「测试连接」。

---

## `jsonPath` 规则

点号分隔的路径，支持数组下标：

| 路径 | 取到 |
|---|---|
| `windows` | 顶层的 `windows` |
| `data.buckets` | `data` 里的 `buckets` |
| `result.0.quota` | `result` 数组第一个元素的 `quota` |
| （留空） | 当前对象本身 |

### 几种常见响应形态

**形态 1：直接给百分比**

```json
{ "usage": [ { "window": "5h", "percent": 34, "resetAt": 1796898424 } ] }
```
```json
"jsonPath": {
  "windows": "usage",
  "used": "percent",
  "resetsAt": "resetAt"
}
```
只填 `used` 不填 `limit` 时，`used` 被当作百分比。

**形态 2：已用/总量**

```json
{ "quota": { "used": 1200, "total": 4000, "reset": "2026-12-10T00:00:00Z" } }
```
```json
"jsonPath": {
  "windows": "",          // 空 = 当前对象；但这里需要数组
  "used": "quota.used",
  "limit": "quota.total",
  "resetsAt": "quota.reset"
}
```
> 单对象的响应需要包一层，或者写个自定义数据源（见 B）。

**形态 3：嵌套数组**

```json
{ "data": { "limits": [
  { "type": "5h", "pct": 12, "reset_at": 1796898424 },
  { "type": "weekly", "pct": 55, "reset_at": 1796898424 }
] } }
```
```json
"jsonPath": {
  "windows": "data.limits",
  "used": "pct",
  "resetsAt": "reset_at",
  "kind": "type"
}
```
没有 `duration` 时，用 `kind` 区分窗口 —— 值里带 `5` 当作 5 小时，带 `7` 或 `week` 当作每周。

### `resetsAt` 支持的格式

- Unix 秒（数字）：`1796898424`
- Unix 毫秒（> 10<sup>12</sup> 自动换算）
- ISO8601：`2026-12-09T13:13:44Z`、`2026-12-09T21:13:44+08:00`、`2026-12-09T13:13:44`

---

## B. 只有本地文件：写个数据源

如果服务把额度存在本地文件里（像 Codex 的会话日志、Antigravity 的 JSON），
加一个数据源函数。

### 第 1 步：在 `collector/collect.py` 里加函数

```python
def src_myservice(card):
    """我的订阅：从本地文件读额度。"""
    out = {"ok": False, "windows": []}
    p = os.path.join(H, ".myservice", "quota.json")
    if not os.path.isfile(p):
        out["error"] = "没找到 ~/.myservice/quota.json"
        return out
    try:
        j = json.load(open(p, encoding="utf-8"))
    except (OSError, ValueError) as e:
        out["error"] = "解析失败: %s" % e
        return out

    for w in j.get("windows", []):
        dur = num(w.get("duration_seconds"))
        k, label = pick_win(dur)          # 18000→five_hour, 604800→seven_day
        out["windows"].append({
            "key": k or "window",
            "label": label or "窗口",
            "used_percent": num(w.get("used_percent")),
            "window_seconds": int(dur) if dur else None,
            "resets_at": num(w.get("resets_at")),
        })

    out["captured_at"] = int(os.path.getmtime(p))
    out["ok"] = bool(out["windows"])
    if not out["ok"]:
        out["error"] = "文件里没有窗口"
    return out
```

### 第 2 步：注册

在同一个文件的 `SOURCES` 字典里加一行：

```python
SOURCES = {
    "codex": src_codex,
    "claude-store": src_claude_store,
    "antigravity": src_antigravity,
    "http-json": src_http_json,
    "manual": src_manual,
    "myservice": src_myservice,      # ← 加这行
}
```

### 第 3 步：配置里用

```json
{
  "id": "myservice",
  "title": "MyService",
  "source": "myservice",
  "logo": "generic",
  "theme": "purple",
  "showFiveHour": true
}
```

---

## 数据源返回值规范

函数接收 `card`（该卡的配置 dict），返回：

```python
{
    "ok": True,                    # 成功与否
    "error": None,                 # 失败时的中文原因
    "plan": "pro",                 # 可选，套餐名
    "account": "a@b.com",          # 可选，账号
    "pool": "Gemini Models",       # 可选，额度池
    "captured_at": 1796521014,     # 可选，数据采集时刻（Unix 秒）
    "windows": [                   # 窗口列表
        {
            "key": "five_hour",       # five_hour / seven_day / 其他
            "label": "5小时",          # 显示名
            "used_percent": 52.0,     # 已用百分比 0-100
            "window_seconds": 18000,  # 窗口长度（决定 key/label 的默认值）
            "resets_at": 1796527800,  # 重置时刻（Unix 秒，绝对时间）
        }
    ]
}
```

关键点：

- `resets_at` **必须是绝对的 Unix 秒**，不能是"还剩多少秒"。
  这样电脑关机后倒计时依然准确。
- `window_seconds` 填 18000 或 604800 会被自动识别成 5 小时 / 每周。
- 返回 `ok: False` 时手机端显示 `error` 的内容。

---

## 给卡片加图标

### 用现成的

`"logo": "gpt"` — 内置 `gpt` `claude` `gemini` `deepseek` `generic`。

### 加自己的

准备 5 个尺寸的 PNG（96dp 基准）：

| 目录 | 像素 |
|---|---|
| `res/drawable-mdpi` | 96 |
| `res/drawable-hdpi` | 144 |
| `res/drawable-xhdpi` | 192 |
| `res/drawable-xxhdpi` | 288 |
| `res/drawable-xxxhdpi` | 384 |

命名成 `logo_你的名字.png`（全小写，只用 `a-z0-9_`），然后：

```json
{ "logo": "你的名字" }
```

程序会自动两套配色：`logo_你的名字.png`（深色墨，用于浅底）
和 `logo_你的名字_w.png`（白色，用于深底）。后者没有就都用前者。

### 从 SVG 生成

`assets/icons-src/` 里有现成的做法：

```bash
cd assets/icons-src
# 编辑 make_logos.py 里的 VARIANTS / COLORS
python make_logos.py      # 渲染到 out_logos/
python install_logos.py   # 装进 android/res/
```

脚本正确实现了 SVG 的 **even-odd 填充规则**，所以 logo 的空心区域会保持镂空。

---

## 完整案例：OpenDesign

一个真实的三方订阅接入。

### 接口

```
GET https://amr-api.open-design.ai/api/v1/workspaces/{WS}/billing/coding-plan-usage
Cookie: SESSION=...
```

### 响应

```json
{
  "tier": "go",
  "eligible": true,
  "windows": [
    { "durationSeconds": 18000, "usedCredits": 666, "limitCredits": 50000,
      "resetsAt": "2026-12-06T01:13:44Z" },
    { "durationSeconds": 604800, "usedCredits": 45801, "limitCredits": 150000,
      "resetsAt": "2026-12-09T13:13:44Z" }
  ]
}
```

### 配置

```json
{
  "id": "opendesign",
  "title": "OpenDesign",
  "vendor": "自建",
  "source": "http-json",
  "logo": "deepseek",
  "theme": "green",
  "showFiveHour": true,
  "http": {
    "url": "https://amr-api.open-design.ai/api/v1/workspaces/WS_ID/billing/coding-plan-usage",
    "headers": { "Cookie": "SESSION=你的会话" },
    "jsonPath": {
      "windows": "windows",
      "used": "usedCredits",
      "limit": "limitCredits",
      "resetsAt": "resetsAt",
      "duration": "durationSeconds",
      "plan": "tier"
    }
  }
}
```

没拿到 OpenDesign 的 logo，所以用了 DeepSeek 的图标 + 绿色主题。
换成自己的 logo 见上一节。

---

## 注意

- `config.json` 里有凭据，**别提交到 git**
- 接口挂了卡片会显示「HTTP xxx」，不影响其他卡
- 采集是串行的，一家慢不拖累别家（各家独立 try）
- 想定时换 cookie？在采集前从别的地方读出来填进配置 —— 但那是你自己的事了
