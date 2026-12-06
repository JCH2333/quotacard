package online.jianchihu.quotacard;

import android.content.Context;
import android.graphics.Color;
import android.graphics.drawable.GradientDrawable;

/**
 * 卡片主题。一套主题 = 背景 + 主文字 + 次文字 + 进度条 + 进度条轨道。
 *
 * 背景故意用半透明（alpha < 255），让桌面壁纸透出来，形成毛玻璃观感。
 */
public final class Theme {
    public final String name;           // 主题名，用于取 drawable
    public final int bgTop, bgBottom;   // 背景渐变（ARGB，仅用于计算亮度）
    public final int title, sub, dim;   // 文字：主 / 次 / 弱
    public final int bar, track;        // 进度条 / 轨道
    public final int radiusDp;

    private Theme(String name, int bgTop, int bgBottom, int title, int sub, int dim,
                  int bar, int track, int radiusDp) {
        this.name = name;
        this.bgTop = bgTop; this.bgBottom = bgBottom;
        this.title = title; this.sub = sub; this.dim = dim;
        this.bar = bar; this.track = track;
        this.radiusDp = radiusDp;
    }

    /** 按名字取主题。未知名字退回 mono。 */
    public static Theme of(String name) {
        if (name == null) name = "mono";
        switch (name) {
            case "light":   // 浅色玻璃 + 深字
                return new Theme("light", 0xF2FFFFFF, 0xE8F2F4F8,
                        0xFF14161A, 0x9914161A, 0x6614161A,
                        0xFF14161A, 0x2414161A, 18);
            case "dark":    // 深色玻璃 + 浅字
                return new Theme("dark", 0xE61A1D24, 0xE6101218,
                        0xFFEDF1F7, 0x99EDF1F7, 0x66EDF1F7,
                        0xFF7AA2FF, 0x33FFFFFF, 18);
            case "claude":  // 黑底暖褐 + 橙
                return new Theme("claude", 0xF22A1F1A, 0xF00E0B0A,
                        0xFFF5EAE3, 0x99D97757, 0x77D97757,
                        0xFFD97757, 0x33D97757, 18);
            case "aurora":  // 蓝紫粉渐变 + 白字
                return new Theme("aurora", 0xF04C6EF5, 0xF0F056C8,
                        0xFFFFFFFF, 0xCCFFFFFF, 0x99FFFFFF,
                        0xFFFFFFFF, 0x4DFFFFFF, 18);
            case "green":
                return new Theme("green", 0xF02FB574, 0xF017804F,
                        0xFF0B2E1E, 0xCC0B2E1E, 0x8A0B2E1E,
                        0xFF0B2E1E, 0x33000000, 18);
            case "blue":
                return new Theme("blue", 0xF03B82F6, 0xF01D4ED8,
                        0xFFFFFFFF, 0xCCFFFFFF, 0x99FFFFFF,
                        0xFFFFFFFF, 0x4DFFFFFF, 18);
            case "deepblue":   // DeepSeek 深蓝
                return new Theme("deepblue", 0xF04D6BFE, 0xF0202C7A,
                        0xFFFFFFFF, 0xCCFFFFFF, 0x99FFFFFF,
                        0xFFFFFFFF, 0x40FFFFFF, 18);
            case "purple":
                return new Theme("purple", 0xF08B5CF6, 0xF06D28D9,
                        0xFFFFFFFF, 0xCCFFFFFF, 0x99FFFFFF,
                        0xFFFFFFFF, 0x4DFFFFFF, 18);
            case "mono":
            default:
                return new Theme("mono", 0xD91C1F26, 0xD914161B,
                        0xFFE8ECF3, 0x99E8ECF3, 0x66E8ECF3,
                        0xFFB9C4D6, 0x33FFFFFF, 18);
        }
    }

    /**
     * 主题对应的 drawable 资源（圆角 + 渐变）。
     * RemoteViews 不能塞动态 Drawable，只能给资源 id。
     */
    public int drawableId() {
        String n = this.name;
        if (n == null) n = "mono";
        switch (n) {
            case "light":  return R.drawable.card_light;
            case "dark":   return R.drawable.card_dark;
            case "claude": return R.drawable.card_claude;
            case "aurora": return R.drawable.card_aurora;
            case "green":  return R.drawable.card_green;
            case "blue":   return R.drawable.card_blue;
            case "deepblue": return R.drawable.card_deepblue;
            case "purple":  return R.drawable.card_purple;
            default:       return R.drawable.card_mono;
        }
    }

    /** 卡片背景：圆角 + 竖向渐变（设置页预览用）。 */
    public GradientDrawable bg(Context c) {
        GradientDrawable d = new GradientDrawable(
                GradientDrawable.Orientation.TOP_BOTTOM, new int[]{bgTop, bgBottom});
        float r = radiusDp * c.getResources().getDisplayMetrics().density;
        d.setCornerRadius(r);
        return d;
    }

    /** 进度条 drawable。 */
    public GradientDrawable barDrawable(Context c) {
        GradientDrawable d = new GradientDrawable();
        d.setColor(bar);
        d.setCornerRadius(3 * c.getResources().getDisplayMetrics().density);
        return d;
    }

    /** 文字颜色是否偏浅（用来决定 logo 用深色版还是白色版）。 */
    /**
     * 卡片底色是否为浅色 —— 决定用深色图标还是白色图标。
     *
     * 判断依据是文字色：浅底配深字、深底配浅字，
     * 所以「文字暗」就等于「底色浅」。
     */
    public boolean isLightBackground() {
        return luminance(title) < 0.5;
    }

    private static double luminance(int argb) {
        double r = Color.red(argb) / 255.0;
        double g = Color.green(argb) / 255.0;
        double b = Color.blue(argb) / 255.0;
        return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    }
}