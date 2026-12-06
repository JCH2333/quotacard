# 配置说明

配置文件是一份 JSON。电脑端用 `config.json`，手机端把它粘进 App 的编辑框。
两端可以不一样（比如电脑端不需要 `server` 以外的美化字段），
但建议保持一致。

校验 schema 在 [`quotacard.schema.json`](../quotacard.schema.json)。

---

## 顶层

```json
{
  "server": { "url": "...", "token": "..." },
  "refreshMinutes": 5,
  "cards": [ ... ]
}
```

| 字段 | 类型 | 说明 |
|---|---|---|
| `server.url` | string | 额度中枢地址。不带尾部斜杠，例如 `https://example.com/quota` |
| `server.token` | string | 访问令牌，与服务端 `token.txt` 一致 |
| `refreshMinutes` | int | 手机多久拉一次，1–60，默认 5 |
| `cards` | array | 卡片列表，最多 8 张 |

---

## 一张卡片

```json
{
  "id": "claude",
  "title": "Claude",
  "vendor": "Anthropic",
  "source": "claude-store",
  "logo": "claude",
  "theme": "claude",
  "showFiveHour": true
}
```

| 字段 | 必填 | 说明 |
|---|---|---|
| `id` | ✓ | 唯一标识，小写字母开头，只含 `a-z0-9_`。采集器和手机靠它配对 |
| `title` | ✓ | 卡片上显示的标题 |
| `vendor` | | 副标题，一般不显示 |
| `source` | | 数据源，见下。省略则这张卡永远显示"暂无数据" |
| `logo` | | 图标名。内置：`gpt` `claude` `gemini` `deepseek` `generic`；或你自己的 |
| `theme` | ✓ | 配色，见下 |
| `showFiveHour` | | `true`（默认）显示 5 小时 + 每周两行；`false` 只显示每周一行 |

---

## `showFiveHour` 两种模式

**这个字段是因为不同订阅的窗口不一样。**

```json
// ChatGPT Plus：只有每周额度
{ "id": "gpt", "showFiveHour": false }
```
```
GPT
每周限额 · 所有模型    周五 19:06 · 4d9h    68%
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

```json
// Claude Pro：5 小时 + 每周
{ "id": "claude", "showFiveHour": true }
```
```
Claude
5 小时限额        11:30 · 1h28m     52%
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
每周 · 所有模型   周三 23:00 · 3d13h  47%
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

即使 `showFiveHour: true`，如果数据里没有 5 小时窗口，也会自动只显示一行。

---

## 主题

| 名字 | 背景 | 文字 | 适合 |
|---|---|---|---|
| `light` | 浅色半透明 `#F5FFFFFF` | 近黑 `#14161A` | ChatGPT、浅色品牌 |
| `dark` | 深色半透明 | 浅 `#EDF1F7` | 通用 |
| `claude` | 黑底暖褐 | 橙 `#D97757` | Anthropic |
| `aurora` | 蓝紫粉渐变 | 白 | Gemini |
| `deepblue` | 深蓝 `#4D6BFE`→`#202C7A` | 白 | DeepSeek 系、深色品牌 |
| `green` | 绿渐变 | 深绿 `#0B2E1E` | 自定义/国产服务 |
| `blue` | 蓝渐变 | 白 | 通用 |
| `purple` | 紫渐变 | 白 | 通用 |
| `mono` | 中性灰玻璃 | 浅 | 不想太花 |

### 加一套主题要改三处

因为 RemoteViews 不支持运行时换 drawable / tint，颜色必须静态写死在布局里：

1. `res/layout/card_<名字>.xml` — 单卡布局（背景、文字色、进度条引用）
2. `res/drawable/bar_<名字>.xml` — 进度条配色
3. `Theme.java` 里加一个 `case`（用于选 layout 和判断深浅底）

logo 会自动跟着走：浅底选深色墨、深底选白色版。

---

## 数据源

### `codex`

读 OpenAI Codex CLI 的会话文件：

```
~/.codex/sessions/**/rollout-*.jsonl
```

取最后一条含 `rate_limits` 的记录。**不需要任何额外配置。**

Codex 很久没跑时数据会是旧的，但 `resets_at` 是绝对时间戳，倒计时依然准确。

### `claude-store`

读 Claude 用量条插件写进 store 的快照：

```
~/.claude/plugins/store/usage-band_*.json  → 键 usage-band:quota
~/.claude/plugins/store/token-weather-*.json → 键 limits
```

两种插件的格式都认。**前提是装了其中一个。**

为什么绕一层？因为 Claude 的 5 小时/7 天额度只存在于 Claude 引擎内部，
官方只在插件 API 的 `session.usage().rateLimits` 里给出。
不调非官方接口是这个项目的底线。

### `antigravity`

读 Google Antigravity 的 ContextMeter：

```
~/AppData/Local/AntigravityContextMeter/accounts_v1.json
```

该文件里可能有多个额度池（Gemini / Claude and GPT）。用 `pool` 字段选：

```json
{ "id": "gemini", "source": "antigravity", "pool": "Gemini Models" }
```

不写则取第一个池。

### `http-json`

**接任意第三方订阅**用这个。见专门教程：
**[CUSTOM-PROVIDER.md](CUSTOM-PROVIDER.md)**

### `manual`

不想接接口，自己在配置里写死：

```json
{
  "id": "myservice",
  "title": "MyService",
  "source": "manual",
  "theme": "purple",
  "windows": [
    { "used_percent": 32, "window_seconds": 604800, "resets_at": 1796898424 }
  ]
}
```

`resets_at` 是 Unix 秒。可以用 `date +%s -d "+3 days"` 之类算。

---

## 常见组合

### 只要 Claude 和 GPT

```json
{
  "server": { "url": "https://example.com/quota", "token": "xxx" },
  "cards": [
    { "id": "gpt", "title": "GPT", "source": "codex", "logo": "gpt",
      "theme": "light", "showFiveHour": false },
    { "id": "claude", "title": "Claude", "source": "claude-store", "logo": "claude",
      "theme": "claude", "showFiveHour": true }
  ]
}
```

### 加一个自己公司的额度接口

```json
{
  "id": "company",
  "title": "内部 AI",
  "source": "http-json",
  "logo": "generic",
  "theme": "blue",
  "showFiveHour": true,
  "http": {
    "url": "https://api.company.com/ai/quota",
    "headers": { "Authorization": "Bearer YOUR_KEY" },
    "jsonPath": {
      "windows": "data.buckets",
      "used": "used",
      "limit": "cap",
      "resetsAt": "reset_at"
    }
  }
}
```

细节见 [CUSTOM-PROVIDER.md](CUSTOM-PROVIDER.md)。

---

## 排查

| 症状 | 原因 |
|---|---|
| 所有卡都"未连接服务器" | `server.url` 错，或手机没网 |
| 所有卡都"令牌无效" | `server.token` 与服务端不一致 |
| 某张卡"暂无数据" | 电脑端没采到这家（跑 `collect.py --dry` 看） |
| 某张卡"等待插件写入" | Claude 那边还没发消息 |
| 卡片顺序不对 | `cards` 数组的顺序就是显示顺序 |
| 改了配置没变 | 点「保存」；或清一下小组件重新添加 |