package online.jianchihu.quotacard;

import android.content.Context;

/** 失败退避。连续失败时隔越来越久再试，成功一次就复位。 */
final class Backoff {

    private static final String K_FAILS = "fail_count";
    private static final String K_NEXT = "next_try_at";

    private Backoff() {}

    /** 记一次失败，返回下次该等的毫秒数。 */
    static long onFail(Context c) {
        int n = Prefs.sp(c).getInt(K_FAILS, 0) + 1;
        // 1, 2, 4, 8, 16 倍刷新间隔，最长 30 分钟
        long base = Prefs.intervalMs(c);
        long wait = base * (1L << Math.min(n - 1, 4));
        wait = Math.min(wait, 30 * 60 * 1000L);
        Prefs.sp(c).edit()
                .putInt(K_FAILS, n)
                .putLong(K_NEXT, System.currentTimeMillis() + wait)
                .apply();
        return wait;
    }

    static void onSuccess(Context c) {
        Prefs.sp(c).edit().remove(K_FAILS).remove(K_NEXT).apply();
    }

    /** 现在该不该重试。 */
    static boolean ready(Context c) {
        long next = Prefs.sp(c).getLong(K_NEXT, 0);
        return System.currentTimeMillis() >= next;
    }

    static int fails(Context c) {
        return Prefs.sp(c).getInt(K_FAILS, 0);
    }

    /** 下次重试还需多久（毫秒），0 表示可以立刻试。 */
    static long remaining(Context c) {
        long next = Prefs.sp(c).getLong(K_NEXT, 0);
        return Math.max(0, next - System.currentTimeMillis());
    }
}
