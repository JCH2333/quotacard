package online.jianchihu.quotacard;

import android.content.Context;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;

import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.net.URLEncoder;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.ThreadFactory;

/**
 * 一次 GET 拉取快照。无重试、无长连接、拉完即退。
 *
 * 如果手机上开着代理导致连不上，那是代理规则的问题 ——
 * 把 server.url 的域名加进代理的直连列表即可（见 docs/TROUBLESHOOT.md）。
 */
public final class Net {
    private static final String TAG = "QuotaCard";

    public interface Cb {
        void onResult(String json, String error);
    }

    private static final ExecutorService POOL = Executors.newSingleThreadExecutor(
            new ThreadFactory() {
                @Override public Thread newThread(Runnable r) {
                    Thread t = new Thread(r, "quota-fetch");
                    t.setDaemon(true);
                    t.setPriority(Thread.MIN_PRIORITY);
                    return t;
                }
            });
    private static final Handler UI = new Handler(Looper.getMainLooper());

    private Net() {}

    /** 从配置里取 base + token。 */
    static String[] serverOf(Context c) {
        try {
            JSONObject cfg = new JSONObject(Prefs.config(c));
            JSONObject s = cfg.optJSONObject("server");
            if (s == null) return new String[]{"", ""};
            return new String[]{s.optString("url", ""), s.optString("token", "")};
        } catch (Exception e) {
            return new String[]{"", ""};
        }
    }

    public static void fetch(Context ctx, final Cb cb) {
        final Context app = ctx.getApplicationContext();
        final String[] sv = serverOf(app);
        if (sv[0].isEmpty() || sv[0].contains("your-server")) {
            Prefs.putError(app, "还没填服务器地址");
            UI.post(new Runnable() {
                @Override public void run() { cb.onResult(null, "还没填服务器地址"); }
            });
            return;
        }
        // 连续失败时退避，避免一直撞同一个错把电耗光
        if (!Backoff.ready(app)) {
            Log.i(TAG, "退避中，还有 " + (Backoff.remaining(app) / 1000) + "s");
            UI.post(new Runnable() {
                @Override public void run() {
                    cb.onResult(Prefs.snapshot(app), Prefs.error(app));
                }
            });
            return;
        }

        POOL.execute(new Runnable() {
            @Override public void run() {
                String json = null, err = null;
                HttpURLConnection c = null;
                try {
                    String base = sv[0];
                    while (base.endsWith("/")) base = base.substring(0, base.length() - 1);
                    String url = base + "/api/v1/snapshot?token="
                            + URLEncoder.encode(sv[1], "UTF-8");
                    Log.i(TAG, "GET " + base + "/api/v1/snapshot");
                    c = (HttpURLConnection) new URL(url).openConnection();
                    c.setConnectTimeout(8000);
                    c.setReadTimeout(8000);
                    c.setRequestMethod("GET");
                    c.setRequestProperty("Accept", "application/json");
                    c.setRequestProperty("User-Agent", "QuotaCard/1.0");
                    int code = c.getResponseCode();
                    Log.i(TAG, "HTTP " + code);
                    if (code == 200) {
                        json = read(c.getInputStream());
                        JSONObject o = new JSONObject(json);
                        if (!o.has("providers")) throw new IllegalStateException("缺 providers");
                    } else if (code == 401) {
                        err = "令牌无效";
                    } else {
                        err = "HTTP " + code;
                    }
                } catch (Exception e) {
                    err = e.getClass().getSimpleName()
                            + (e.getMessage() == null ? "" : ": " + e.getMessage());
                    Log.e(TAG, "fetch failed: " + err);
                } finally {
                    if (c != null) try { c.disconnect(); } catch (Exception ignored) {}
                }
                final String fj = json, fe = err;
                if (fj != null) {
                    Prefs.putSnapshot(app, fj, System.currentTimeMillis());
                    Backoff.onSuccess(app);
                } else {
                    String e = fe == null ? "未知错误" : fe;
                    Prefs.putError(app, e);
                    long wait = Backoff.onFail(app);
                    Log.i(TAG, "失败第 " + Backoff.fails(app) + " 次，" + (wait / 1000) + "s 后重试");
                }
                UI.post(new Runnable() {
                    @Override public void run() { cb.onResult(fj, fe); }
                });
            }
        });
    }

    private static String read(InputStream in) throws Exception {
        ByteArrayOutputStream bo = new ByteArrayOutputStream();
        byte[] buf = new byte[4096];
        int n;
        while ((n = in.read(buf)) > 0) bo.write(buf, 0, n);
        in.close();
        return bo.toString("UTF-8");
    }
}