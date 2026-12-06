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
    public final int bgTop, bgBottom;   // 背景渐变（ARGB）
    public final int title, sub, dim;   // 文字：主 / 次 / 弱
    public final int bar, track;        // 进度条 / 轨道
    public final int radiusDp;

    private Theme(int bgTop, int bgBottom, int title, int sub, int dim,
                  int bar, int track, int radiusDp) {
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
                return new Theme(0xF2FFFFFF, 0xE8F2F4F8,
                        0xFF14161A, 0x9914161A, 0x6614161A,
                        0xFF14161A, 0x2414161A, 18);
            case "dark":    // 深色玻璃 + 浅字
                return new Theme(0xE61A1D24, 0xE6101218,
                        0xFFEDF1F7, 0x99EDF1F7, 0x66EDF1F7,
                        0xFF7AA2FF, 0x33FFFFFF, 18);
            case "claude":  // 黑底暖褐 + 橙
                return new Theme(0xF22A1F1A, 0xF00E0B0A,
                        0xFFF5EAE3, 0x99D97757, 0x77D97757,
                        0xFFD97757, 0x33D97757, 18);
            case "aurora":  // 蓝紫粉渐变 + 白字
                return new Theme(0xF04C6EF5, 0xF0F056C8,
                        0xFFFFFFFF, 0xCCFFFFFF, 0x99FFFFFF,
                        0xFFFFFFFF, 0x4DFFFFFF, 18);
            case "green":
                return new Theme(0xF02FB574, 0xF017804F,
                        0xFF0B2E1E, 0xCC0B2E1E, 0x8A0B2E1E,
                        0xFF0B2E1E, 0x33000000, 18);
            case "blue":
                return new Theme(0xF03B82F6, 0xF01D4ED8,
                        0xFFFFFFFF, 0xCCFFFFFF, 0x99FFFFFF,
                        0xFFFFFFFF, 0x4DFFFFFF, 18);
            case "purple":
                return new Theme(0xF08B5CF6, 0xF06D28D9,
                        0xFFFFFFFF, 0xCCFFFFFF, 0x99FFFFFF,
                        0xFFFFFFFF, 0x4DFFFFFF, 18);
            case "mono":
            default:
                return new Theme(0xD91C1F26, 0xD914161B,
                        0xFFE8ECF3, 0x99E8ECF3, 0x66E8ECF3,
                        0xFFB9C4D6, 0x33FFFFFF, 18);
        }
    }

    /** 卡片背景：圆角 + 竖向渐变。 */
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
    public boolean isDarkText() {
        return luminance(title) > 0.5;
    }

    private static double luminance(int argb) {
        double r = Color.red(argb) / 255.0;
        double g = Color.green(argb) / 255.0;
        double b = Color.blue(argb) / 255.0;
        return 0.2126 * r + 0.7152 * g + 0.0722 * b;
    }
}
