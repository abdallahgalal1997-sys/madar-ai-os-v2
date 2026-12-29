package com.madar.field;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.SharedPreferences;
import android.content.res.Configuration;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.os.Build;
import android.view.HapticFeedbackConstants;
import android.view.View;
import android.view.WindowInsets;
import android.widget.*;

/** Native presentation only. Existing session, GPS, sync and business handlers remain authoritative. */
final class MadarUnityUi {
    private final Activity a;
    private final SharedPreferences prefs;
    final MadarPalette palette;
    final boolean dark;
    MadarUnityUi(Activity activity){
        a=activity;prefs=a.getSharedPreferences("madar_unity_appearance",0);
        palette=MadarPalette.select(prefs.getString("palette","royal"));
        dark=prefs.contains("dark")?prefs.getBoolean("dark",false):
          (a.getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK)==Configuration.UI_MODE_NIGHT_YES;
    }
    int dp(float value){return Math.round(value*a.getResources().getDisplayMetrics().density);}
    GradientDrawable surface(int color,int stroke,int radius){
        GradientDrawable shape=new GradientDrawable();
        shape.setColor(color);shape.setCornerRadius(dp(radius));if(stroke!=0)shape.setStroke(dp(1),stroke);return shape;
    }
    void screen(ScrollView scroll,LinearLayout area){
        scroll.setFillViewport(true);scroll.setBackgroundColor(palette.canvas(dark));
        if(Build.VERSION.SDK_INT>=30){
            a.getWindow().setDecorFitsSystemWindows(false);
            android.view.WindowInsetsController controller=a.getWindow().getInsetsController();
            if(controller!=null){
                int flags=android.view.WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS|android.view.WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
                controller.setSystemBarsAppearance(dark?0:flags,flags);
            }
        }
        area.setOrientation(LinearLayout.VERTICAL);area.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        int pad=dp(16);area.setPadding(pad,pad,pad,pad);
        scroll.setOnApplyWindowInsetsListener((v,insets)->{
            if(Build.VERSION.SDK_INT>=30){
                android.graphics.Insets bars=insets.getInsets(WindowInsets.Type.systemBars()|WindowInsets.Type.displayCutout());
                int bottom=Math.max(bars.bottom,insets.getInsets(WindowInsets.Type.ime()).bottom);
                v.setPadding(bars.left,bars.top,bars.right,bottom);
            }else{
                v.setPadding(0,0,0,0); // Legacy decor already applies system-bar insets.
            }
            return insets;
        });
        a.getWindow().setStatusBarColor(palette.canvas(dark));
        a.getWindow().setNavigationBarColor(palette.canvas(dark));
        scroll.addView(area);a.setContentView(scroll);scroll.requestApplyInsets();
    }
    void text(TextView t){t.setTextSize(16);t.setTextColor(palette.ink(dark));t.setPadding(dp(3),dp(7),dp(3),dp(7));}
    void title(TextView t){text(t);t.setTextSize(25);t.setTypeface(Typeface.DEFAULT_BOLD);}
    void status(TextView t){text(t);t.setPadding(dp(14),dp(12),dp(14),dp(12));t.setBackground(surface(palette.surface(dark),palette.focus(dark),16));}
    void button(Button b){
        b.setAllCaps(false);b.setTextSize(16);b.setTextColor(0xFFFFFFFF);b.setMinHeight(dp(50));b.setMinimumHeight(dp(50));
        b.setPadding(dp(16),dp(10),dp(16),dp(10));
        b.setBackground(new RippleDrawable(ColorStateList.valueOf(0x44FFFFFF),surface(palette.nav,0,15),null));
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.bottomMargin=dp(8);b.setLayoutParams(lp);
    }
    void secondary(Button b){
        button(b);
        b.setTextColor(palette.ink(dark));
        b.setBackground(new RippleDrawable(ColorStateList.valueOf(0x22648099),
                surface(palette.surface(dark),0,15),null));
    }
    void input(EditText e){
        e.setTextSize(16);e.setTextColor(palette.ink(dark));e.setHintTextColor(dark?0xFFBAC5D4:0xFF536476);
        e.setMinHeight(dp(50));e.setPadding(dp(14),dp(10),dp(14),dp(10));e.setBackground(surface(palette.surface(dark),palette.focus(dark),12));
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.bottomMargin=dp(10);e.setLayoutParams(lp);
    }
    void spinner(Spinner s){s.setMinimumHeight(dp(48));s.setPadding(dp(10),0,dp(10),0);s.setBackground(surface(palette.surface(dark),palette.focus(dark),12));}
    void feedback(View v){v.performHapticFeedback(HapticFeedbackConstants.KEYBOARD_TAP);}
    void brand(LinearLayout area){
        ImageView logo=new ImageView(a);logo.setImageResource(R.drawable.madar_identity);logo.setAdjustViewBounds(true);
        logo.setScaleType(ImageView.ScaleType.FIT_CENTER);logo.setContentDescription("هوية مدار الرسمية");
        logo.setBackground(surface(palette.nav,0,16));logo.setClipToOutline(true);logo.setPadding(dp(6),dp(5),dp(6),dp(5));
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,dp(82));lp.bottomMargin=dp(12);area.addView(logo,lp);
    }
    void appearance(Runnable redraw){
        MadarPalette[] choices=MadarPalette.values();String[] labels=new String[choices.length];
        for(int i=0;i<choices.length;i++)labels[i]=choices[i].label;
        new AlertDialog.Builder(a).setTitle("لون مدار").setSingleChoiceItems(labels,palette.ordinal(),(dialog,index)->{
            prefs.edit().putString("palette",choices[index].id).apply();dialog.dismiss();redraw.run();
        }).setNeutralButton(dark?"الوضع الفاتح":"الوضع الداكن",(dialog,index)->{
            prefs.edit().putBoolean("dark",!dark).apply();redraw.run();
        }).setNegativeButton("إلغاء",null).show();
    }
}
