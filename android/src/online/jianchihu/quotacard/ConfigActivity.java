package online.jianchihu.quotacard;

import android.app.Activity;
import android.os.Bundle;
import android.text.Editable;
import android.text.TextWatcher;
import android.view.View;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.RemoteViews;
import android.widget.TextView;

import org.json.JSONObject;

/**
 * 设置页。
 *
 * 顶部是配置 JSON 编辑框，下面是实时预览（同一套渲染代码，
 * 桌面长什么样这里就长什么样）。
 */
public class ConfigActivity extends Activity {

    private EditText edConfig;
    private TextView tvStatus;
    private FrameLayout previewHost;
    private boolean dirty = false;

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);
        setContentView(R.layout.activity_config);

        edConfig = findViewById(R.id.edConfig);
        tvStatus = findViewById(R.id.tvStatus);
        previewHost = findViewById(R.id.previewHost);
        Button btnApply = findViewById(R.id.btnApply);
        Button btnTest = findViewById(R.id.btnTest);
        Button btnReset = findViewById(R.id.btnReset);

        edConfig.setText(Prefs.config(this));
        edConfig.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int a, int b, int c) {}
            @Override public void onTextChanged(CharSequence s, int a, int b, int c) {}
            @Override public void afterTextChanged(Editable s) { dirty = true; }
        });

        btnApply.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                applyConfig();
                QuotaWidgetProvider.refresh(ConfigActivity.this);
            }
        });

        btnTest.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                applyConfig();
                tvStatus.setText("测试中…");
                Net.fetch(ConfigActivity.this, new Net.Cb() {
                    @Override public void onResult(String json, String err) {
                        if (json == null) {
                            tvStatus.setText("连接失败：" + err);
                        } else {
                            tvStatus.setText(summarize(json));
                        }
                        refreshPreview();
                    }
                });
            }
        });

        btnReset.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                edConfig.setText(Prefs.DEFAULT_CONFIG);
                tvStatus.setText("已重置为示例配置");
                refreshPreview();
            }
        });

        refreshPreview();
    }

    @Override
    protected void onResume() {
        super.onResume();
        refreshPreview();
    }

    private void applyConfig() {
        String txt = edConfig.getText().toString().trim();
        try {
            new JSONObject(txt);   // 只校验是合法 JSON
            Prefs.saveConfig(this, txt);
            Prefs.clearError(this);
            tvStatus.setText("配置已保存");
            dirty = false;
            refreshPreview();
        } catch (Exception e) {
            tvStatus.setText("JSON 格式有误：" + e.getMessage());
        }
    }

    private void refreshPreview() {
        if (previewHost == null) return;
        try {
            RemoteViews rv = QuotaWidgetProvider.build(this);
            previewHost.removeAllViews();
            View v = rv.apply(this, previewHost);
            if (v == null) {
                tvStatus.setText("预览失败：RemoteViews 返回空");
                return;
            }
            int h = (int) (getResources().getDisplayMetrics().density * 440);
            v.setLayoutParams(new FrameLayout.LayoutParams(
                    FrameLayout.LayoutParams.MATCH_PARENT, h));
            previewHost.addView(v);
        } catch (Exception e) {
            tvStatus.setText("预览失败：" + e);
        }
    }

    private String summarize(String json) {
        StringBuilder sb = new StringBuilder("连接正常。\n");
        try {
            JSONObject root = new JSONObject(json);
            org.json.JSONArray ps = root.optJSONArray("providers");
            int n = ps == null ? 0 : ps.length();
            long age = root.optLong("age_seconds", 0);
            sb.append("供应商 ").append(n).append(" 家，数据 ")
              .append(age / 60).append(" 分钟前\n");
            for (int i = 0; i < n; i++) {
                JSONObject p = ps.getJSONObject(i);
                sb.append("\n· ").append(p.optString("id", "?"))
                  .append(p.optBoolean("ok") ? "" : "  [读取失败]");
                org.json.JSONArray ws = p.optJSONArray("windows");
                if (ws != null) {
                    for (int k = 0; k < ws.length(); k++) {
                        JSONObject w = ws.getJSONObject(k);
                        sb.append("\n    ").append(w.optString("label", ""))
                          .append("  ").append(String.format("%.1f%%", w.optDouble("used_percent", 0)));
                    }
                }
            }
        } catch (Exception ignored) {}
        return sb.toString();
    }
}
