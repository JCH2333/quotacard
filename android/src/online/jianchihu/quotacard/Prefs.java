package online.jianchihu.quotacard;

import android.content.Context;
import android.content.SharedPreferences;

/** 本地配置与缓存。全部 SharedPreferences，无后台服务。 */
public final class Prefs {
    private static final String NAME = "quotacard";
    private static final String K_CONFIG = "config_json";
    private static final String K_SNAPSHOT = "last_snapshot";
    private static final String K_FETCH_AT = "last_fetch_at";
    private static final String K_ERROR = "last_error";

    private Prefs() {}

    static SharedPreferences sp(Context c) {
        return c.getApplicationContext().getSharedPreferences(NAME, Context.MODE_PRIVATE);
    }

    /** 用户配置（server.url / token / cards）。首次启动写入示例配置。 */
    public static String config(Context c) {
        String v = sp(c).getString(K_CONFIG, null);
        if (v == null || v.trim().isEmpty()) {
            v = DEFAULT_CONFIG;
            sp(c).edit().putString(K_CONFIG, v).apply();
        }
        return v;
    }

    public static void saveConfig(Context c, String json) {
        sp(c).edit().putString(K_CONFIG, json).apply();
    }

    public static void putSnapshot(Context c, String json, long at) {
        sp(c).edit().putString(K_SNAPSHOT, json).putLong(K_FETCH_AT, at)
                .remove(K_ERROR).apply();
    }

    public static void putError(Context c, String err) {
        sp(c).edit().putString(K_ERROR, err).apply();
    }

    public static void clearError(Context c) {
        sp(c).edit().remove(K_ERROR).apply();
    }

    public static String snapshot(Context c) {
        return sp(c).getString(K_SNAPSHOT, null);
    }

    public static long fetchAt(Context c) {
        return sp(c).getLong(K_FETCH_AT, 0L);
    }

    public static String error(Context c) {
        return sp(c).getString(K_ERROR, null);
    }

    /** 刷新间隔（毫秒），来自配置的 refreshMinutes。 */
    static long intervalMs(Context c) {
        try {
            org.json.JSONObject cfg = new org.json.JSONObject(config(c));
            int m = cfg.optInt("refreshMinutes", 5);
            if (m < 1) m = 1;
            if (m > 60) m = 60;
            return m * 60 * 1000L;
        } catch (Exception e) {
            return 5 * 60 * 1000L;
        }
    }

    /** 首次启动的占位配置：一张示例卡，用户改完即用。 */
    public static final String DEFAULT_CONFIG = "{"
            + "\"server\":{"
            + "\"url\":\"https://your-server.example.com/quota\","
            + "\"token\":\"CHANGE_ME\"},"
            + "\"refreshMinutes\":5,"
            + "\"cards\":[{"
            + "\"id\":\"demo\",\"title\":\"示例卡片\",\"vendor\":\"\","
            + "\"logo\":\"gpt\",\"theme\":\"light\",\"showFiveHour\":true}]}";
}