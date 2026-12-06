package online.jianchihu.quotacard;

import android.content.Context;

/** logo 名字 → drawable 资源。内置几个品牌，其余按文件名找。 */
public final class Logo {
    private Logo() {}

    /** 已知品牌：{填充色版本, 白色版本}。 */
    public static int resolve(Context c, String name, boolean wantDarkInk) {
        if (name == null) name = "";
        String key = name.toLowerCase().trim();
        int id = 0;
        switch (key) {
            case "gpt":
            case "openai":
            case "chatgpt":
                // wantDarkInk = 深色墨（浅底时用），对应不带 _w 的版本
                id = wantDarkInk ? R.drawable.logo_gpt : R.drawable.logo_gpt_w;
                break;
            case "claude":
            case "anthropic":
                // 橙色图标，深浅底都可用（深底时略暗，换成白色版更清楚）
                id = wantDarkInk ? R.drawable.logo_claude : R.drawable.logo_claude_w;
                break;
            case "gemini":
            case "google":
                // 白色四角星，浅底上看不见 → 浅底时用深色版
                id = wantDarkInk ? R.drawable.logo_gemini_dark : R.drawable.logo_gemini;
                break;
            case "deepseek":
                id = wantDarkInk ? R.drawable.logo_deepseek : R.drawable.logo_deepseek_w;
                break;
            default:
                // 用户放进 res/drawable-*/ 的自定义 logo：logo_<key>
                if (key.matches("[a-z][a-z0-9_]{0,23}")) {
                    id = c.getResources().getIdentifier(
                            "logo_" + key, "drawable", c.getPackageName());
                }
                break;
        }
        if (id == 0) {
            id = wantDarkInk ? R.drawable.logo_generic : R.drawable.logo_generic_w;
        }
        return id;
    }
}