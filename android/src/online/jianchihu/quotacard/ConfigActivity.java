package online.jianchihu.quotacard;

import android.app.Activity;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.os.Bundle;
import android.view.LayoutInflater;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.RemoteViews;
import android.widget.TextView;
import android.widget.Toast;

import org.json.JSONArray;
import org.json.JSONObject;

import java.util.List;

/**
 * 设置 / 自维护面板。
 *
 * 设计目标：日常维护在这里就能做完，不需要电脑、不需要命令行。
 *   · 一眼看出通不通、哪家挂了、该怎么办
 *   · 一键刷新 / 重载配置 / 导入文件
 *   · 诊断结论可复制，发给别人看
 *   · 高级功能（改 JSON）收在折叠区，日常不用碰
 */
public class ConfigActivity extends Activity {

    private EditText edConfig;
    private TextView tvStatus, tvConnState, tvConnDetail, tvAdvToggle;
    private FrameLayout previewHost;
    private LinearLayout diagList, advancedBody;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        setContentView(R.layout.activity_config);

        edConfig = findViewById(R.id.edConfig);
        tvStatus = findViewById(R.id.tvStatus);
        tvConnState = findViewById(R.id.tvConnState);
        tvConnDetail = findViewById(R.id.tvConnDetail);
        tvAdvToggle = findViewById(R.id.tvAdvToggle);
        previewHost = findViewById(R.id.previewHost);
        diagList = findViewById(R.id.diagList);
        advancedBody = findViewById(R.id.advancedBody);

        Button btnRefresh = findViewById(R.id.btnRefresh);
        Button btnReload = findViewById(R.id.btnReload);
        Button btnReimport = findViewById(R.id.btnReimport);
        Button btnCopyDiag = findViewById(R.id.btnCopyDiag);
        Button btnApply = findViewById(R.id.btnApply);
        Button btnTest = findViewById(R.id.btnTest);
        Button btnReset = findViewById(R.id.btnReset);
        View advHeader = findViewById(R.id.advancedHeader);

        edConfig.setText(Prefs.config(this));

        // ── 快捷操作 ──────────────────────────────
        btnRefresh.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                tvStatus.setText("刷新中…");
                Backoff.onSuccess(ConfigActivity.this);   // 手动刷新时清掉退避
                QuotaWidgetProvider.refresh(ConfigActivity.this);
                v.postDelayed(new Runnable() {
                    @Override public void run() { updatePanel(); }
                }, 2500);
            }
        });

        btnReload.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                edConfig.setText(Prefs.config(ConfigActivity.this));
                updatePanel();
                toast("配置已重载");
            }
        });

        btnReimport.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                importFromFile();
            }
        });

        btnCopyDiag.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                String text = buildDiagText();
                ClipboardManager cm =
                        (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
                if (cm != null) {
                    cm.setPrimaryClip(ClipData.newPlainText("QuotaCard 诊断", text));
                    toast("诊断已复制");
                }
            }
        });

        // ── 高级折叠 ──────────────────────────────
        advHeader.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                boolean open = advancedBody.getVisibility() == View.VISIBLE;
                advancedBody.setVisibility(open ? View.GONE : View.VISIBLE);
                tvAdvToggle.setText(open ? "展开" : "收起");
            }
        });

        btnApply.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                applyConfig();
                QuotaWidgetProvider.refresh(ConfigActivity.this);
                v.postDelayed(new Runnable() {
                    @Override public void run() { updatePanel(); }
                }, 2500);
            }
        });

        btnTest.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                applyConfig();
                tvStatus.setText("测试中…");
                Net.fetch(ConfigActivity.this, new Net.Cb() {
                    @Override public void onResult(String json, String err) {
                        tvStatus.setText(json != null ? "连接正常" : "失败：" + err);
                        updatePanel();
                    }
                });
            }
        });

        btnReset.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                edConfig.setText(Prefs.DEFAULT_CONFIG);
                tvStatus.setText("已重置为示例配置，改好后点保存");
                updatePanel();
            }
        });
    }

    @Override
    protected void onResume() {
        super.onResume();
        // 打开面板时如果数据已经明显过期，顺手拉一次 —— 用户不用自己点刷新
        long age = System.currentTimeMillis() - Prefs.fetchAt(this);
        if (Prefs.fetchAt(this) == 0 || age > Prefs.intervalMs(this) * 2) {
            Net.fetch(this, new Net.Cb() {
                @Override public void onResult(String json, String error) {
                    updatePanel();
                }
            });
        }
        updatePanel();
    }

    // ══════════════════════════════════════════════
    //  面板刷新
    // ══════════════════════════════════════════════
    private void updatePanel() {
        String cfg = Prefs.config(this);
        String snap = Prefs.snapshot(this);
        long fetchAt = Prefs.fetchAt(this);
        String err = Prefs.error(this);

        // ① 状态总览
        if (err == null && snap != null) {
            tvConnState.setText("已连接");
            tvConnState.setTextColor(0xFF4ADE80);
            tvConnDetail.setText("数据" + ago(fetchAt) + "更新");
        } else if (snap != null) {
            tvConnState.setText("离线（显示旧数据）");
            tvConnState.setTextColor(0xFFFFA94D);
            tvConnDetail.setText("上次成功 " + ago(fetchAt));
        } else {
            tvConnState.setText("未连接");
            tvConnState.setTextColor(0xFFFF7A7A);
            tvConnDetail.setText(err != null ? err : "还没成功拉过数据");
        }
        // 只有在「没连上」时才提退避；连上了就不该显示失败计数
        int fails = Backoff.fails(this);
        if (err != null && fails > 0) {
            long rem = Backoff.remaining(this);
            tvConnDetail.append(String.format("　·　连续失败 %d 次，%s后重试",
                    fails, rem > 0 ? rem / 1000 + "s" : "即将"));
        }

        // ② 诊断
        List<Diagnose.Item> items = Diagnose.run(this, cfg, snap, fetchAt, err);
        renderDiag(items);

        // ③ 预览
        refreshPreview();
    }

    private void renderDiag(List<Diagnose.Item> items) {
        diagList.removeAllViews();
        LayoutInflater inf = LayoutInflater.from(this);
        for (Diagnose.Item it : items) {
            View v = inf.inflate(R.layout.item_diag, diagList, false);
            TextView dot = v.findViewById(R.id.dot);
            TextView title = v.findViewById(R.id.title);
            TextView detail = v.findViewById(R.id.detail);
            TextView action = v.findViewById(R.id.action);

            int color;
            switch (it.level) {
                case 0:  color = 0xFF4ADE80; break;   // 绿
                case 1:  color = 0xFFFFA94D; break;   // 橙
                default: color = 0xFFFF7A7A; break;   // 红
            }
            dot.setTextColor(color);
            title.setText(it.title);

            if (it.detail != null && !it.detail.isEmpty()) {
                detail.setText(it.detail);
                detail.setVisibility(View.VISIBLE);
            }
            if (it.action != null && !it.action.isEmpty()) {
                action.setText("→ " + it.action);
                action.setVisibility(View.VISIBLE);
            }
            diagList.addView(v);
        }
    }

    private void refreshPreview() {
        try {
            RemoteViews rv = QuotaWidgetProvider.build(this);
            previewHost.removeAllViews();
            View v = rv.apply(this, previewHost);
            if (v == null) return;
            float dp = getResources().getDisplayMetrics().density;
            v.setLayoutParams(new FrameLayout.LayoutParams(
                    FrameLayout.LayoutParams.MATCH_PARENT, (int) (dp * 440)));
            previewHost.addView(v);
        } catch (Exception e) {
            tvStatus.setText("预览失败：" + e.getMessage());
        }
    }

    // ══════════════════════════════════════════════
    //  工具
    // ══════════════════════════════════════════════
    private String ago(long ms) {
        if (ms <= 0) return "从未";
        long m = Math.max(0, System.currentTimeMillis() - ms) / 60000L;
        if (m < 1) return "刚刚";
        if (m < 60) return m + " 分钟前";
        if (m < 1440) return (m / 60) + " 小时前";
        return (m / 1440) + " 天前";
    }

    private String buildDiagText() {
        StringBuilder sb = new StringBuilder();
        sb.append("QuotaCard 诊断\n");
        sb.append("时间：").append(new java.text.SimpleDateFormat("yyyy-MM-dd HH:mm:ss",
                java.util.Locale.getDefault()).format(new java.util.Date())).append("\n");
        sb.append("状态：").append(tvConnState.getText()).append("（")
          .append(tvConnDetail.getText()).append("）\n\n");
        for (Diagnose.Item it : Diagnose.run(this, Prefs.config(this),
                Prefs.snapshot(this), Prefs.fetchAt(this), Prefs.error(this))) {
            sb.append("[").append(it.level == 0 ? "OK" : it.level == 1 ? "注意" : "问题")
              .append("] ").append(it.title).append("\n");
            if (it.detail != null && !it.detail.isEmpty())
                sb.append("      ").append(it.detail).append("\n");
            if (it.action != null && !it.action.isEmpty())
                sb.append("      → ").append(it.action).append("\n");
        }
        return sb.toString();
    }

    private void applyConfig() {
        String txt = edConfig.getText().toString().trim();
        try {
            new JSONObject(txt);
            Prefs.saveConfig(this, txt);
            Prefs.clearError(this);
            Backoff.onSuccess(this);
            tvStatus.setText("配置已保存");
            updatePanel();
        } catch (Exception e) {
            tvStatus.setText("JSON 格式有误：" + e.getMessage());
        }
    }

    /**
     * 从文件导入。按顺序找几个常见位置：
     *   应用外部目录 /files/config.json（adb push 到这里最方便）
     *   /sdcard/Download/quotacard-config.json
     */
    private void importFromFile() {
        String[] paths = {
                getExternalFilesDir(null) != null
                        ? getExternalFilesDir(null).getAbsolutePath() + "/config.json" : null,
                getFilesDir().getAbsolutePath() + "/config.json",
                "/sdcard/Download/quotacard-config.json",
        };
        for (String p : paths) {
            if (p == null) continue;
            java.io.File f = new java.io.File(p);
            if (!f.isFile()) continue;
            try {
                StringBuilder sb = new StringBuilder();
                java.io.BufferedReader r = new java.io.BufferedReader(
                        new java.io.InputStreamReader(new java.io.FileInputStream(f), "UTF-8"));
                String line;
                while ((line = r.readLine()) != null) sb.append(line).append('\n');
                r.close();
                String txt = sb.toString().trim();
                new JSONObject(txt);
                Prefs.saveConfig(this, txt);
                Prefs.clearError(this);
                Backoff.onSuccess(this);
                edConfig.setText(txt);
                tvStatus.setText("已从 " + p + " 导入");
                updatePanel();
                QuotaWidgetProvider.refresh(this);
                return;
            } catch (Exception e) {
                tvStatus.setText("导入失败（" + p + "）：" + e.getMessage());
                return;
            }
        }
        tvStatus.setText("没找到配置文件。放到 /sdcard/Download/quotacard-config.json 再试");
    }

    private void toast(String msg) {
        Toast.makeText(this, msg, Toast.LENGTH_SHORT).show();
    }
}