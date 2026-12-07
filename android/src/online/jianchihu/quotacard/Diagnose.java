package online.jianchihu.quotacard;

import android.content.Context;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.List;

/**
 * 自诊断。
 *
 * 把「哪里坏了」翻译成「你该做什么」——所有判断都在本地做，
 * 不需要 AI、不需要外部工具，用户点一下面板就能看到结论。
 */
final class Diagnose {

    /** 一条诊断结论。 */
    static final class Item {
        final int level;        // 0 正常，1 注意，2 要处理
        final String title;     // 一句话结论
        final String detail;    // 展开说明（可为空）
        final String action;    // 建议操作（可为空）

        Item(int level, String title, String detail, String action) {
            this.level = level;
            this.title = title;
            this.detail = detail;
            this.action = action;
        }
    }

    private Diagnose() {}

    /**
     * @param cfgJson  当前配置
     * @param snapJson 最新快照（可为 null）
     * @param fetchAt  上次拉取时刻
     * @param err      上次拉取错误（可为 null）
     */
    static List<Item> run(Context ctx, String cfgJson, String snapJson,
                          long fetchAt, String err) {
        List<Item> out = new ArrayList<Item>();
        long now = System.currentTimeMillis();

        // ── 1. 配置本身 ──────────────────────────────
        JSONObject cfg = null;
        try {
            cfg = new JSONObject(cfgJson);
        } catch (Exception e) {
            out.add(new Item(2, "配置不是合法 JSON", e.getMessage(),
                    "点「重置」恢复示例，再逐段改回来"));
            return out;
        }

        JSONObject server = cfg.optJSONObject("server");
        String url = server == null ? "" : server.optString("url", "");
        String token = server == null ? "" : server.optString("token", "");

        if (url.isEmpty() || url.contains("your-server")) {
            out.add(new Item(2, "还没填服务器地址",
                    "当前：" + (url.isEmpty() ? "(空)" : url),
                    "把 server.url 改成你自己的额度中枢地址"));
        } else if (!url.startsWith("http")) {
            out.add(new Item(2, "服务器地址格式不对",
                    "当前：" + url, "应该以 http:// 或 https:// 开头"));
        } else if (url.startsWith("http://") && !isLan(url)) {
            out.add(new Item(1, "用的是明文 HTTP",
                    "公网传输建议走 HTTPS，否则令牌可能被看到",
                    "给服务器配个证书，把 url 改成 https://"));
        }

        if (token.isEmpty() || token.equals("CHANGE_ME")) {
            out.add(new Item(2, "令牌没填", "server.token 是空的",
                    "填上服务端 /srv/quotacard/token.txt 里的那串"));
        }

        JSONArray cards = cfg.optJSONArray("cards");
        if (cards == null || cards.length() == 0) {
            out.add(new Item(2, "一张卡都没配", "",
                    "在 cards 数组里至少加一项"));
        }

        // ── 2. 拉取本身 ──────────────────────────────
        int interval = Math.max(1, cfg.optInt("refreshMinutes", 5));
        if (err != null && !err.isEmpty()) {
            out.add(classifyNetError(err));
        } else if (fetchAt <= 0) {
            out.add(new Item(2, "还没成功拉到过数据", "",
                    "点「测试连接」看看具体报什么错"));
        }

        // ── 3. 采集链路（关键：区分"拉取失败"和"服务端数据本身就是旧的"）──
        //
        // 手机每 5 分钟拉一次都可能成功，但如果电脑端采集停了，
        // 服务端那份快照就会一直不动，卡片上的数字看起来"没变化"。
        // 这种情况拉取日志全是 200，光看手机是发现不了的。
        if (snapJson != null) {
            try {
                JSONObject snap = new JSONObject(snapJson);
                long nowSec = now / 1000L;
                long staleSec = snap.optLong("age_seconds", -1);
                long receivedAt = snap.optLong("received_at", 0);

                if (staleSec >= 0) {
                    long staleMin = staleSec / 60L;
                    long warnMin = Math.max(15, interval * 3L);

                    if (staleMin > 12 * 60L) {
                        out.add(new Item(2,
                                "电脑端已经 " + (staleMin / 1440 > 0
                                        ? (staleMin / 1440) + " 天" : (staleMin / 60) + " 小时")
                                        + " 没上报了",
                                "服务器上那份数据停在 " + stamp(receivedAt),
                                "检查电脑上 QuotaCard 的计划任务是否还在跑"));
                    } else if (staleMin > warnMin) {
                        out.add(new Item(1,
                                "电脑端采集可能停了（数据 " + staleMin + " 分钟没变）",
                                "服务器上的快照停在 " + stamp(receivedAt)
                                        + "，刷新间隔是 " + interval + " 分钟",
                                "去电脑上看一眼计划任务 QuotaCard 是否启用"));
                    }
                }
            } catch (Exception ignored) {
            }
        }

        // ── 3. 各家数据 ──────────────────────────────
        if (snapJson != null) {
            try {
                JSONObject snap = new JSONObject(snapJson);
                JSONArray provs = snap.optJSONArray("providers");
                if (provs != null) {
                    for (int i = 0; i < provs.length(); i++) {
                        JSONObject p = provs.optJSONObject(i);
                        if (p == null) continue;
                        String id = p.optString("id", "?");
                        if (p.optBoolean("ok", true)) {
                            // 有窗口用尽时给个提示，但不算故障
                            JSONArray ws2 = p.optJSONArray("windows");
                            if (ws2 != null) {
                                for (int k = 0; k < ws2.length(); k++) {
                                    JSONObject w2 = ws2.optJSONObject(k);
                                    if (w2 != null && w2.optBoolean("exhausted", false)) {
                                        out.add(new Item(1,
                                                displayName(id) + "：额度已用尽",
                                                w2.optString("label", "") + " 剩余额度为 0",
                                                "等 "
                                                + w2.optString("reset_at_iso", "重置时间")
                                                + " 恢复"));
                                        break;
                                    }
                                }
                            }
                            continue;
                        }

                        Item it = providerError(id, p.optString("error", ""));
                        if (it != null) out.add(it);
                    }
                }
            } catch (Exception ignored) {
            }
        }

        // ── 5. 一切都好时给一条汇总 ──────────────────
        boolean anyBad = false;
        for (Item i : out) if (i.level >= 2) anyBad = true;
        if (!anyBad && out.isEmpty()) {
            String detail = "";
            if (fetchAt > 0) {
                long appMin = (now - fetchAt) / 60000L;
                detail = "手机 " + (appMin < 1 ? "刚刚" : appMin + " 分钟前") + "拉取";
                if (snapJson != null) {
                    try {
                        long sv = new JSONObject(snapJson).optLong("age_seconds", -1);
                        if (sv >= 0) {
                            detail += " · 电脑端 " + (sv / 60 < 1 ? "刚刚" : (sv / 60) + " 分钟前")
                                    + "上报";
                        }
                    } catch (Exception ignored) {
                    }
                }
            }
            out.add(new Item(0, "一切正常", detail, ""));
        }

        // 按严重程度排：要处理的排前面
        List<Item> sorted = new ArrayList<Item>();
        for (Item i : out) if (i.level >= 2) sorted.add(i);
        for (Item i : out) if (i.level == 1) sorted.add(i);
        for (Item i : out) if (i.level == 0) sorted.add(i);
        return sorted;
    }

    /** 把采集器返回的错误翻译成可操作的结论。 */
    private static Item providerError(String id, String e) {
        String name = displayName(id);
        if (e == null) e = "";

        if (e.contains("HTTP 401") || e.contains("令牌") || e.contains("401")) {
            return new Item(2, name + "：登录态过期了", e,
                    "重新登录一次该服务，再更新配置里的 cookie");
        }
        if (e.contains("HTTP 403")) {
            return new Item(2, name + "：被拒绝了（403）", e,
                    "可能是账号权限或地区限制，换个网络试试");
        }
        if (e.contains("HTTP 5")) {
            return new Item(1, name + "：对方服务器出错", e,
                    "这不是你的问题，等一会儿再刷新");
        }
        if (e.contains("Timeout") || e.contains("timeout")) {
            return new Item(2, name + "：请求超时", e,
                    "检查该服务的接口是否可达；开了代理的话加进直连");
        }
        if (e.contains("UnknownHost") || e.contains("resolve")) {
            return new Item(2, name + "：域名解析失败", e,
                    "多半是代理的 fake-ip 拦了，把域名加进直连规则");
        }
        if (e.contains("插件") || e.contains("store")) {
            return new Item(1, name + "：还没写入数据", e,
                    "打开 " + name + " 客户端发一条消息，它就会记录额度");
        }
        if (e.contains("没有") || e.contains("找不到")) {
            return new Item(1, name + "：在本机找不到数据来源", e,
                    "确认那台电脑上装了这个客户端，并且用过它");
        }
        if (e.isEmpty()) {
            return new Item(1, name + "：读取失败（没给原因）", "",
                    "先点「立即刷新」，还不行就重装客户端");
        }
        return new Item(1, name + "：" + e, "", "点「立即刷新」重试");
    }

    private static String displayName(String id) {
        if ("gpt".equals(id) || "codex".equals(id)) return "GPT";
        if ("claude".equals(id)) return "Claude";
        if ("gemini".equals(id)) return "Gemini";
        if ("opendesign".equals(id)) return "OpenDesign";
        return id;
    }

    /** 拉取阶段的错误。 */
    private static Item classifyNetError(String err) {
        if (err.contains("401") || err.contains("令牌")) {
            return new Item(2, "令牌不对", err,
                    "手机配置的 server.token 与服务端不一致，抄一遍服务端的");
        }
        if (err.contains("UnknownHost") || err.contains("resolve")) {
            return new Item(2, "服务器域名解析不了", err,
                    "手机的代理可能把域名劫持了，把域名加进直连规则");
        }
        if (err.contains("Timeout") || err.contains("timeout")) {
            return new Item(2, "连服务器超时", err,
                    "检查服务器是否在跑（curl .../quota/healthz）");
        }
        if (err.contains("还没填")) {
            return new Item(2, "还没填服务器地址", "", "看上面第一条");
        }
        if (err.contains("HTTP 5")) {
            return new Item(1, "服务器出错了", err, "看服务端日志 systemctl status quotacard");
        }
        return new Item(2, "拉取失败", err, "点「测试连接」看详细信息");
    }

    /** epoch 秒 → "12-07 19:20" */
    private static String stamp(long epochSec) {
        if (epochSec <= 0) return "未知时间";
        return new java.text.SimpleDateFormat("MM-dd HH:mm",
                java.util.Locale.getDefault()).format(new java.util.Date(epochSec * 1000L));
    }

    /** 判断是不是局域网地址（http 在这些上不算问题）。 */
    private static boolean isLan(String url) {
        return url.contains("192.168.") || url.contains("10.")
                || url.contains("127.0.0.1") || url.contains("localhost")
                || url.matches(".*://172\\.(1[6-9]|2\\d|3[01])\\..*");
    }
}