# QuotaCard

> 把各家 AI 订阅的额度，变成手机桌面上的玻璃卡片。

一台电脑、一台服务器、一部手机。电脑只在你开机时被动采集，跑完即退；
手机随时能看到 5 小时和每周额度用了多少、什么时候重置。

![卡片示意](docs/preview.png)

---

## 它解决什么问题

ChatGPT、Claude、Gemini 都有 5 小时滚动窗口和每周额度。
用量散在各自的客户端里，想一眼看全得挨个打开。

QuotaCard 把它们收进桌面一张卡：

```
Claude
5 小时限额         16:30 · 3h58m        5%
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
每周               周三 23:00 · 3d10h   49%
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
```

四张卡各一个配色：GPT 白底、Claude 黑底橙字、Gemini 彩色渐变、
DeepSeek 系深蓝。logo 垫在文字下方做成水印。

- **重置时刻**和**还剩多久**同时给出，不用自己算
- 电脑关机后倒计时照走（基于绝对时间戳），额度百分比不再增长
- 不常驻、不自启、无常驻进程 —— 计划任务每 5 分钟跑一次，45 毫秒结束

---

## 架构

```
┌─────────────┐      POST       ┌──────────────┐      GET       ┌─────────────┐
│   你的电脑    │ ─────────────▶ │  你的服务器    │ ◀────────────  │    手机      │
│             │   HTTPS+token   │              │   HTTPS+token   │             │
│ 计划任务      │                 │  quota-hub   │                 │  AppWidget  │
│ 每 5 分钟     │                 │  存快照+算倒计时│                 │  每 5 分钟    │
└─────────────┘                 └──────────────┘                 └─────────────┘
```

**为什么要有服务器**：
手机离开家里的局域网也要能看。服务器只做"存 + 按现在时间算剩余"，
不主动抓任何数据。

**不想要服务器？** 把 `server.url` 指向电脑的局域网地址也行，
代价是出门就看不了（见 [docs/NO-SERVER.md](docs/NO-SERVER.md)）。

---

## 快速开始

### 1. 服务端

```bash
# 需要 Python 3.8+，纯标准库
git clone https://github.com/YOU/quotacard.git
cd quotacard

sudo mkdir -p /srv/quotacard/{bin,data}
sudo cp server/quota_hub.py /srv/quotacard/bin/
sudo cp server/quotacard.service /etc/systemd/system/
echo "换成你自己的随机串" | sudo tee /srv/quotacard/token.txt
sudo chmod 600 /srv/quotacard/token.txt
sudo systemctl daemon-reload && sudo systemctl enable --now quotacard
```

nginx 反代（可选，但 HTTPS 强烈建议）：

```nginx
location /quota/ {
    proxy_pass http://127.0.0.1:8460/;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
}
```

验证：

```bash
curl https://your-server/quota/healthz
# {"ok":true,"now":...,"has_snapshot":false,"providers":[]}
```

### 2. 电脑端

```bash
pip install -r collector/requirements.txt   # 其实没有依赖，跑个形式
cp config.example.json config.json
# 编辑 config.json：填 server.url / server.token
python collector/collect.py --dry            # 先看能不能读到
python collector/collect.py                  # 真的上报一次
```

配定时任务（Windows）：

```powershell
schtasks /Create /TN QuotaCard /TR "'C:\Python311\pythonw.exe' 'D:\quotacard\collector\run.py'" /SC MINUTE /MO 5 /RL LIMITED /F
```

Linux / macOS 用 cron：

```cron
*/5 * * * * /usr/bin/python3 /opt/quotacard/collector/collect.py >/dev/null 2>&1
```

### 3. 手机

下载 APK（或自己构建），装好后：

1. 打开 **QuotaCard 设置**
2. 把 `config.json` 里的内容粘进编辑框（或直接在这里改）
3. 点**测试连接**确认通
4. 桌面长按 → 小部件 → 找到 **QuotaCard** 拖上去

---

## 配置

全部配置就是一份 JSON。改它就能增删卡片、换配色和图标。

```json
{
  "server": { "url": "https://your-server/quota", "token": "你的令牌" },
  "refreshMinutes": 5,
  "cards": [
    {
      "id": "claude",
      "title": "Claude",
      "vendor": "Anthropic",
      "source": "claude-store",
      "logo": "claude",
      "theme": "claude",
      "showFiveHour": true
    }
  ]
}
```

完整字段说明见 **[docs/CONFIG.md](docs/CONFIG.md)**。

---

## 内置数据源

| `source` | 读什么 | 需要什么 |
|---|---|---|
| `codex` | OpenAI Codex CLI 会话里的 `rate_limits` | 用过 Codex CLI |
| `claude-store` | Claude 用量条的引擎快照 | 装了 [usage-band](https://github.com/JCH2333/claude-usage-band) 插件 |
| `antigravity` | Google Antigravity 的 ContextMeter | 装了 Antigravity |
| `http-json` | **任意**返回 JSON 的计费接口 | 自己填 URL / header / 字段映射 |
| `manual` | 配置里手写的数字 | 无 |

**第三方订阅怎么接**：[docs/CUSTOM-PROVIDER.md](docs/CUSTOM-PROVIDER.md)
手把手教你把一个新的订阅服务接进来。

---

## 内置主题

| `theme` | 观感 | 适合 |
|---|---|---|
| `light` | 浅色毛玻璃 + 深字 | ChatGPT、浅色品牌 |
| `dark` | 深色玻璃 + 浅字 | 通用 |
| `claude` | 黑底暖褐 + 橙字 `#D97757` | Anthropic |
| `aurora` | 蓝紫粉渐变 + 白字 | Gemini |
| `deepblue` | 深蓝渐变 `#4D6BFE→#202C7A` + 白字 | DeepSeek 系 |
| `green` `blue` `purple` | 单色渐变 | 通用 |
| `mono` | 中性灰玻璃 | 不想太花 |

主题都是半透明的，桌面壁纸会透出来。

**每套主题对应一份 `card_<theme>.xml` 布局 + `bar_<theme>.xml` 进度条。**
颜色全部静态写在布局里——因为 RemoteViews 不支持运行时换 drawable 或 tint
（详见 [CONTRIBUTING.md](CONTRIBUTING.md)）。加一套主题 = 加两个 XML + 一个 `case`。

---

## 内置 logo

`gpt` · `claude` · `gemini` · `deepseek` · `generic`

想加自己的：把 PNG 放进 `android/res/drawable-xxxhdpi/logo_你的名字.png`
（96dp 基准，5 个密度），配置里写 `"logo": "你的名字"`。

---

## 日常维护

打开 App 就是自维护面板：

- **状态一目了然**：已连接 / 离线（显示旧数据）/ 未连接
- **诊断会说人话**：把「HTTP 401」翻译成「令牌不对，抄一遍服务端的」
- **一键刷新 / 重载配置 / 导入文件**
- **自动退避**：连续失败时逐次拉长重试间隔，不白耗电
- **复制诊断**：结论可以拷出来发给别人

详见 [docs/SELF-CARE.md](docs/SELF-CARE.md)。

面板解决不了的（比如手机开着代理导致连不上），看
[docs/TROUBLESHOOT.md](docs/TROUBLESHOOT.md)。

---

## 命令行（可选）

不想用手机点，也可以用 `cli/quotacard.py` 一条命令管两边：

```bash
python cli/quotacard.py status      # 两边状态一览
python cli/quotacard.py collect     # 电脑采集并上报
python cli/quotacard.py push        # 配置推到手机
python cli/quotacard.py refresh     # 让手机立刻刷新
python cli/quotacard.py dump        # 读回手机配置 + 快照
python cli/quotacard.py shots       # 手机截图
python cli/quotacard.py install     # 装/更新 APK
```

需要 adb 在 PATH 里（或设 `ADB=/path/to/adb`）。

底层是 App 里的 `CmdBridge` 广播接收器，支持 `SET_CONFIG` / `IMPORT_CONFIG` /
`REFRESH` / `DUMP_CONFIG` 四个动作。配置走应用私有目录（push 过去不需要存储权限），
dump 写文件后拉取（避开 logcat 长度截断和 adb 中文路径问题）。

---

## 自己构建 APK

不需要 Android Studio，也不需要 Gradle。

```bash
# 装 SDK 组件（约 250 MB）
sdkmanager "platforms;android-35" "build-tools;35.0.0"

export ANDROID_SDK_ROOT=/path/to/sdk
export KS_PASS=你的签名密码
python android/build_apk.py
# → android/quotacard.apk
```

构建脚本会自己处理两个坑：aapt2 不认中文路径（复制到 ASCII 目录），
以及 `android.jar` 里没有 `LambdaMetafactory`（源码不用 lambda）。

---

## 隐私与安全

- 采集器**只读**本地文件，不改任何供应商的配置、凭据、缓存
- Claude 只读插件通过**官方引擎 API**写出的快照，不碰 OAuth token、不调非官方端点
- 服务端除 `/healthz` 外全部要 token，token 文件权限 600
- 快照里只有百分比和时间戳，没有对话内容、没有密钥

---

## 目录

```
quotacard/
├── server/            额度中枢（Python 标准库）+ systemd + nginx 片段
├── collector/         采集器（配置驱动）+ 局域网模式
├── cli/               手机控制命令行
├── android/           AppWidget 源码 + 无 Gradle 构建
├── assets/            logo 矢量源 + 渲染脚本
├── packaging/         一键安装脚本（Windows 任务 / Linux systemd）
├── docs/              配置、自定义供应商、排障、日常维护
├── config.example.json
└── quotacard.schema.json
```

---

## License

MIT