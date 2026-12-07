package online.jianchihu.quotacard;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.os.SystemClock;
import android.util.Log;
import android.view.View;
import android.widget.RemoteViews;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.ArrayList;
import java.util.Calendar;
import java.util.List;

/**
 * 桌面小组件。卡片数量、标题、配色、logo 全部来自 config。
 *
 * 不常驻：AlarmManager 每 N 分钟唤醒一次拉数据，画完即退。
 */
public class QuotaWidgetProvider extends AppWidgetProvider {

    public static final String ACTION_TICK = "online.jianchihu.quotacard.ACTION_TICK";
    public static final String ACTION_REFRESH = "online.jianchihu.quotacard.ACTION_REFRESH";

    private static final String TAG = "QuotaCard";
    private static final int MAX_CARDS = 8;
    private static final long DEFAULT_INTERVAL = 5 * 60 * 1000L;
    /** 水印 logo 的透明度（0-255）。约 11%，够看出形状又不抢文字。 */
    private static final int WATERMARK_ALPHA = 28;

    @Override
    public void onUpdate(Context ctx, AppWidgetManager mgr, int[] ids) {
        for (int id : ids) render(ctx, mgr, id);
        schedule(ctx);
        refresh(ctx);
    }

    @Override
    public void onReceive(Context ctx, Intent intent) {
        String a = intent == null ? null : intent.getAction();
        if (ACTION_TICK.equals(a)) {
            schedule(ctx);
            refresh(ctx);
            return;
        }
        if (ACTION_REFRESH.equals(a)) {
            render(ctx);
            refresh(ctx);
            schedule(ctx);
            return;
        }
        super.onReceive(ctx, intent);
        if (Intent.ACTION_BOOT_COMPLETED.equals(a)
                || Intent.ACTION_MY_PACKAGE_REPLACED.equals(a)) {
            schedule(ctx);
            refresh(ctx);
        }
    }

    @Override public void onEnabled(Context ctx) { schedule(ctx); }
    @Override public void onDisabled(Context ctx) { cancel(ctx); }

    // ── 定时 ────────────────────────────────────────────────
    private static long intervalMs(Context ctx) {
        try {
            JSONObject cfg = new JSONObject(Prefs.config(ctx));
            int m = cfg.optInt("refreshMinutes", 5);
            if (m < 1) m = 1;
            if (m > 60) m = 60;
            return m * 60 * 1000L;
        } catch (Exception e) {
            return DEFAULT_INTERVAL;
        }
    }

    private static PendingIntent tickIntent(Context ctx) {
        Intent i = new Intent(ctx, QuotaWidgetProvider.class).setAction(ACTION_TICK);
        return PendingIntent.getBroadcast(ctx, 1001, i,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    private static void schedule(Context ctx) {
        AlarmManager am = (AlarmManager) ctx.getSystemService(Context.ALARM_SERVICE);
        if (am == null) return;
        long iv = intervalMs(ctx);
        try {
            am.setInexactRepeating(AlarmManager.ELAPSED_REALTIME,
                    SystemClock.elapsedRealtime() + iv, iv, tickIntent(ctx));
        } catch (Exception ignored) {}
    }

    private static void cancel(Context ctx) {
        AlarmManager am = (AlarmManager) ctx.getSystemService(Context.ALARM_SERVICE);
        if (am == null) return;
        try { am.cancel(tickIntent(ctx)); } catch (Exception ignored) {}
    }

    // ── 数据 ────────────────────────────────────────────────
    static void refresh(final Context ctx) {
        Net.fetch(ctx, new Net.Cb() {
            @Override public void onResult(String json, String error) { render(ctx); }
        });
    }

    static void render(Context ctx) {
        AppWidgetManager mgr = AppWidgetManager.getInstance(ctx);
        if (mgr == null) return;
        int[] ids;
        try {
            ids = mgr.getAppWidgetIds(new ComponentName(ctx, QuotaWidgetProvider.class));
        } catch (Exception e) { return; }
        for (int id : ids) render(ctx, mgr, id);
    }

    private static void render(Context ctx, AppWidgetManager mgr, int widgetId) {
        try {
            mgr.updateAppWidget(widgetId, build(ctx));
        } catch (Exception e) {
            Log.e(TAG, "updateAppWidget failed", e);
        }
    }

    /** 构造一份绑定好数据的 RemoteViews。设置页预览也用它。 */
    static RemoteViews build(Context ctx) {
        RemoteViews root = new RemoteViews(ctx.getPackageName(), R.layout.widget_main);

        Intent ri = new Intent(ctx, QuotaWidgetProvider.class).setAction(ACTION_REFRESH);
        root.setOnClickPendingIntent(R.id.cardHost, PendingIntent.getBroadcast(ctx, 1002, ri,
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE));

        JSONObject cfg;
        try {
            cfg = new JSONObject(Prefs.config(ctx));
        } catch (Exception e) {
            root.setViewVisibility(R.id.emptyHint, View.VISIBLE);
            root.setTextViewText(R.id.emptyHint, "配置有误：JSON 解析失败");
            return root;
        }

        JSONArray cards = cfg.optJSONArray("cards");
        if (cards == null) cards = new JSONArray();

        String snap = Prefs.snapshot(ctx);
        String err = Prefs.error(ctx);
        long fetchAt = Prefs.fetchAt(ctx);
        long now = System.currentTimeMillis();

        JSONObject provMap = new JSONObject();
        long drift = 0;
        if (snap != null) {
            try {
                JSONObject s = new JSONObject(snap);
                long st = s.optLong("server_time", 0L);
                if (st > 0) drift = now - st * 1000L;
                JSONArray ps = s.optJSONArray("providers");
                if (ps != null) {
                    for (int i = 0; i < ps.length(); i++) {
                        JSONObject p = ps.optJSONObject(i);
                        if (p != null) provMap.put(p.optString("id"), p);
                    }
                }
            } catch (Exception e) {
                Log.w(TAG, "snapshot parse failed", e);
            }
        }

        // 四张卡各自独立，中间留缝（模板里的 paddingStart/End 负责左右留白）
        // RemoteViews.addView 是往同一个 ViewGroup 里累积的。
        // 不清空的话，每次刷新都会在末尾再追加一遍，表现为"重复的 GPT"。
        root.removeAllViews(R.id.cardHost);

        int shown = Math.min(cards.length(), MAX_CARDS);
        for (int i = 0; i < shown; i++) {
            JSONObject card = cards.optJSONObject(i);
            if (card == null) continue;
            JSONObject p = provMap.optJSONObject(card.optString("id"));
            root.addView(R.id.cardHost, buildCard(ctx, card, p, drift, now));
        }

        if (shown == 0) {
            root.setViewVisibility(R.id.emptyHint, View.VISIBLE);
            root.setTextViewText(R.id.emptyHint,
                    "还没有卡片\n打开「QuotaCard 设置」添加或导入配置");
        } else {
            root.setViewVisibility(R.id.emptyHint, View.GONE);
        }

        // 脚注：数据多久前拿到
        if (snap == null) {
            root.setTextViewText(R.id.footNote, err != null ? "未连接服务器" : "");
        } else {
            root.setTextViewText(R.id.footNote,
                    ageText(now - fetchAt) + (err != null ? " · 离线" : ""));
        }
        return root;
    }

    /** 一张卡。 */
    private static RemoteViews buildCard(Context ctx, JSONObject card, JSONObject p,
                                         long drift, long now) {
        String title = card.optString("title", card.optString("id", "?"));
        Theme th = Theme.of(card.optString("theme", "mono"));

        // 每套主题一份布局：背景、文字色、进度条样式都在 layout 里静态定好。
        // RemoteViews 不能动态换 drawable / ColorStateList，只能在 inflate 时选对 layout。
        int layout = ctx.getResources().getIdentifier(
                "card_" + th.name, "layout", ctx.getPackageName());
        if (layout == 0) layout = R.layout.card_mono;
        RemoteViews rv = new RemoteViews(ctx.getPackageName(), layout);

        rv.setTextViewText(R.id.title, title);

        int logoId = Logo.resolve(ctx, card.optString("logo", ""), th.isLightBackground());
        rv.setImageViewResource(R.id.logo, logoId);
        rv.setImageViewResource(R.id.watermark, logoId);

        // 背景：用预置的圆角渐变 drawable。
        // （setBackgroundColor 会吃掉圆角，setBackgroundDrawable 在 RemoteViews 里不存在）

        if (p == null) {
            rv.setViewVisibility(R.id.row1, View.GONE);
            rv.setViewVisibility(R.id.row2, View.GONE);
            rv.setViewVisibility(R.id.errorText, View.VISIBLE);
            rv.setTextViewText(R.id.errorText, "暂无数据");
            rv.setTextViewText(R.id.note, "");
            return rv;
        }

        boolean ok = p.optBoolean("ok", true);
        JSONArray ws = p.optJSONArray("windows");

        // 右上角留空：各家数据源刷新节奏不同，显示"几小时前"只会让人以为坏了
        rv.setTextViewText(R.id.note, "");

        if (!ok || ws == null || ws.length() == 0) {
            rv.setViewVisibility(R.id.row1, View.GONE);
            rv.setViewVisibility(R.id.row2, View.GONE);
            rv.setViewVisibility(R.id.errorText, View.VISIBLE);
            rv.setTextViewText(R.id.errorText, friendly(p.optString("error", "")));
            return rv;
        }

        // 按配置分拣：showFiveHour=false 时只取每周
        boolean wantFive = card.optBoolean("showFiveHour", true);
        JSONObject five = null, seven = null;
        for (int i = 0; i < ws.length(); i++) {
            JSONObject w = ws.optJSONObject(i);
            if (w == null) continue;
            String k = w.optString("key", "");
            String l = w.optString("label", "");
            boolean isFive = k.contains("five") || l.contains("5");
            boolean isSeven = k.contains("seven") || l.contains("7");
            if (isFive && five == null) five = w;
            else if (isSeven && seven == null) seven = w;
        }

        JSONObject row1, row2 = null;
        if (wantFive) {
            row1 = five != null ? five : seven;
            row2 = five != null ? seven : null;
        } else {
            row1 = seven != null ? seven : five;
        }

        bindRow(ctx, rv, 1, row1, th, drift, now, row2 == null);
        bindRow(ctx, rv, 2, row2, th, drift, now, false);

        if (row1 == null) {
            rv.setViewVisibility(R.id.errorText, View.VISIBLE);
            rv.setTextViewText(R.id.errorText, "暂无窗口");
        } else {
            rv.setViewVisibility(R.id.errorText, View.GONE);
        }
        return rv;
    }

    private static void bindRow(Context ctx, RemoteViews rv, int slot, JSONObject w,
                                Theme th, long drift, long now, boolean single) {
        int rowId    = slot == 1 ? R.id.row1 : R.id.row2;
        int labelId  = slot == 1 ? R.id.label1 : R.id.label2;
        int resetId  = slot == 1 ? R.id.reset1 : R.id.reset2;
        int pctId    = slot == 1 ? R.id.pct1 : R.id.pct2;
        int barId    = slot == 1 ? R.id.bar1 : R.id.bar2;

        if (w == null) {
            rv.setViewVisibility(rowId, View.GONE);
            return;
        }
        rv.setViewVisibility(rowId, View.VISIBLE);

        rv.setTextViewText(labelId, label(w.optString("label", ""), single));

        double pct = -1;
        try {
            if (!w.isNull("used_percent")) pct = w.optDouble("used_percent", -1);
        } catch (Exception ignored) {}
        boolean exhausted = w.optBoolean("exhausted", false)
                || (pct >= 99.5 && w.optLong("resets_at", 0L) > 0);

        if (pct < 0) {
            rv.setTextViewText(pctId, "—");
            rv.setProgressBar(barId, 100, 0, false);
        } else {
            int p = (int) Math.round(Math.max(0, Math.min(100, pct)));
            rv.setTextViewText(pctId, exhausted ? "用尽" : p + "%");
            rv.setProgressBar(barId, 100, p, false);
        }



        long resetSec = w.optLong("resets_at", 0L);
        if (resetSec <= 0) {
            rv.setTextViewText(resetId, "");
            return;
        }
        long remainMs = resetSec * 1000L - (now - drift);
        String clock = clockText(resetSec);
        if (remainMs <= 0) {
            rv.setTextViewText(resetId, clock + " 已重置");
        } else if (exhausted) {
            // 用尽时把「多久后恢复」说清楚，比单纯倒计时有用
            rv.setTextViewText(resetId, clock + " 恢复 · " + leftText(remainMs));
        } else {
            rv.setTextViewText(resetId, clock + " · " + leftText(remainMs));
        }
    }

    /** 窗口名 → 人话。 */
    private static String label(String s, boolean single) {
        if (s == null) return "";
        if (s.contains("5")) return "5 小时限额";
        if (s.contains("7")) return single ? "每周限额" : "每周";
        return s;
    }

    private static String clockText(long epochSec) {
        Calendar c = Calendar.getInstance();
        c.setTimeInMillis(epochSec * 1000L);
        String hm = String.format("%02d:%02d",
                c.get(Calendar.HOUR_OF_DAY), c.get(Calendar.MINUTE));
        long rem = epochSec - System.currentTimeMillis() / 1000L;
        if (rem > 0 && rem < 24L * 3600L) return hm;
        String[] wd = {"周日", "周一", "周二", "周三", "周四", "周五", "周六"};
        return wd[c.get(Calendar.DAY_OF_WEEK) - 1] + " " + hm;
    }

    private static String leftText(long ms) {
        long s = ms / 1000L;
        if (s <= 0) return "已重置";
        long d = s / 86400L, h = (s % 86400L) / 3600L, m = (s % 3600L) / 60L;
        if (d > 0) return d + "d" + h + "h";
        if (h > 0) return h + "h" + m + "m";
        return Math.max(1, m) + "m";
    }

    private static String ageText(long ms) {
        long m = Math.max(0, ms) / 60000L;
        if (m < 1) return "刚刚更新";
        if (m < 60) return m + " 分钟前";
        if (m < 1440) return (m / 60) + " 小时前";
        return (m / 1440) + " 天前";
    }

    private static String friendly(String e) {
        if (e == null || e.isEmpty()) return "暂无数据";
        if (e.contains("HTTP 401")) return "令牌无效";
        if (e.contains("Timeout") || e.contains("timeout")) return "网络超时";
        if (e.contains("插件")) return "等插件写入额度";
        return e.length() > 26 ? e.substring(0, 26) + "…" : e;
    }
}