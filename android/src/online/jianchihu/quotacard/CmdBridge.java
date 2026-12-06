package online.jianchihu.quotacard;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.util.Log;

/**
 * 命令行桥。让 adb / 脚本能直接控制小组件，不经过设置页。
 *
 * 用法（走 adb）：
 * ─────────────────────────────────────────────────────────
 *   # 设置配置（JSON 放在 extras 里）
 *   adb shell am broadcast -a online.jianchihu.quotacard.SET_CONFIG \
 *       -n online.jianchihu.quotacard/.CmdBridge \
 *       --es config '{"server":{...},"cards":[...]}'
 *
 *   # 从手机上的文件导入
 *   adb shell am broadcast -a online.jianchihu.quotacard.IMPORT_CONFIG \
 *       -n online.jianchihu.quotacard/.CmdBridge \
 *       --es path /sdcard/Download/quotacard-config.json
 *
 *   # 只刷新，不改配置
 *   adb shell am broadcast -a online.jianchihu.quotacard.REFRESH \
 *       -n online.jianchihu.quotacard/.CmdBridge
 *
 *   # 读回当前配置（结果写在 logcat 里）
 *   adb shell am broadcast -a online.jianchihu.quotacard.DUMP_CONFIG \
 *       -n online.jianchihu.quotacard/.CmdBridge
 *   adb logcat -d -s QuotaCard
 *
 * 安全：这个 receiver 不导出（exported=false），只有同 uid 或 adb 能触发
 *       —— adb shell 有特殊权限可以发给未导出的组件。
 */
public class CmdBridge extends BroadcastReceiver {

    private static final String TAG = "QuotaCard";

    @Override
    public void onReceive(Context ctx, Intent it) {
        if (it == null) return;
        String a = it.getAction();
        if (a == null) return;

        Context app = ctx.getApplicationContext();

        switch (a) {
            case "online.jianchihu.quotacard.SET_CONFIG": {
                String cfg = it.getStringExtra("config");
                if (cfg == null || cfg.trim().isEmpty()) {
                    Log.e(TAG, "SET_CONFIG 缺少 --es config");
                    return;
                }
                try {
                    new org.json.JSONObject(cfg);      // 校验
                } catch (Exception e) {
                    Log.e(TAG, "SET_CONFIG JSON 无效: " + e.getMessage());
                    return;
                }
                Prefs.saveConfig(app, cfg);
                Prefs.clearError(app);
                Backoff.onSuccess(app);
                Log.i(TAG, "SET_CONFIG ok, " + cfg.length() + " bytes");
                QuotaWidgetProvider.refresh(app);
                break;
            }
            case "online.jianchihu.quotacard.IMPORT_CONFIG": {
                String path = it.getStringExtra("path");
                String err;
                if (path != null && !path.trim().isEmpty()) {
                    err = importFile(app, path.trim());
                } else {
                    // 没给路径：按顺序找默认位置
                    err = null;
                    String last = "没有找到配置文件";
                    for (String p : defaultPaths(app)) {
                        if (p == null) continue;
                        String e = importFile(app, p);
                        if (e == null) { last = null; path = p; break; }
                        last = e;
                    }
                    err = last;
                }
                if (err == null) {
                    Log.i(TAG, "IMPORT_CONFIG ok from " + path);
                    QuotaWidgetProvider.refresh(app);
                } else {
                    Log.e(TAG, "IMPORT_CONFIG failed: " + err);
                }
                break;
            }
            case "online.jianchihu.quotacard.REFRESH": {
                Log.i(TAG, "REFRESH");
                QuotaWidgetProvider.refresh(app);
                break;
            }
            case "online.jianchihu.quotacard.DUMP_CONFIG": {
                // logcat 对长消息有截断，所以写文件，再由 adb pull 取回
                String err = dumpToFile(app);
                if (err == null) {
                    Log.i(TAG, "DUMP ok -> " + dumpFile(app).getAbsolutePath());
                } else {
                    Log.e(TAG, "DUMP failed: " + err);
                }
                break;
            }
            default:
                break;
        }
    }

    /** DUMP 的输出文件。 */
    static java.io.File dumpFile(Context ctx) {
        java.io.File ext = ctx.getExternalFilesDir(null);
        java.io.File dir = ext != null ? ext : ctx.getFilesDir();
        return new java.io.File(dir, "dump.json");
    }

    /**
     * 把当前配置与快照写成一份 JSON 文件，供 adb pull 取回。
     * 用文件是因为 logcat 单条消息有长度上限，长配置会被截断。
     */
    static String dumpToFile(Context ctx) {
        try {
            org.json.JSONObject out = new org.json.JSONObject();
            out.put("package", ctx.getPackageName());
            out.put("version", versionName(ctx));
            try {
                out.put("config", new org.json.JSONObject(Prefs.config(ctx)));
            } catch (Exception e) {
                out.put("config_raw", Prefs.config(ctx));
            }
            String snapStr = Prefs.snapshot(ctx);
            if (snapStr != null) {
                try {
                    out.put("snapshot", new org.json.JSONObject(snapStr));
                } catch (Exception ignored) {}
            }
            out.put("error", Prefs.error(ctx) == null ? "" : Prefs.error(ctx));
            out.put("fetch_at", Prefs.fetchAt(ctx));

            java.io.File f = dumpFile(ctx);
            java.io.FileWriter w = new java.io.FileWriter(f, false);
            w.write(out.toString(2));
            w.close();
            return null;
        } catch (Exception e) {
            return e.getClass().getSimpleName() + ": " + e.getMessage();
        }
    }

    private static String versionName(Context ctx) {
        try {
            return ctx.getPackageManager()
                    .getPackageInfo(ctx.getPackageName(), 0).versionName;
        } catch (Exception e) {
            return "?";
        }
    }

    /** 默认查找顺序：应用私有目录优先（adb push 不需要存储权限）。 */
    static String[] defaultPaths(Context ctx) {
        java.io.File ext = ctx.getExternalFilesDir(null);
        return new String[]{
                ext != null ? ext.getAbsolutePath() + "/config.json" : null,
                ctx.getFilesDir().getAbsolutePath() + "/config.json",
                "/sdcard/Download/quotacard-config.json",
                "/sdcard/quotacard-config.json",
        };
    }

    /** 读文件进配置。成功返回 null，失败返回原因。 */
    static String importFile(Context ctx, String path) {
        java.io.File f = new java.io.File(path);
        if (!f.isFile()) return "文件不存在: " + path;
        try {
            StringBuilder sb = new StringBuilder();
            java.io.BufferedReader r = new java.io.BufferedReader(
                    new java.io.InputStreamReader(new java.io.FileInputStream(f), "UTF-8"));
            String line;
            while ((line = r.readLine()) != null) sb.append(line).append('\n');
            r.close();
            String txt = sb.toString().trim();
            new org.json.JSONObject(txt);
            Prefs.saveConfig(ctx, txt);
            Prefs.clearError(ctx);
            Backoff.onSuccess(ctx);   // 换配置了，退避该清零
            return null;
        } catch (Exception e) {
            return e.getClass().getSimpleName() + ": " + e.getMessage();
        }
    }
}