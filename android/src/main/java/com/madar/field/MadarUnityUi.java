package com.madar.field;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.SharedPreferences;
import android.content.res.Configuration;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.graphics.Canvas;
import android.graphics.ColorFilter;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PixelFormat;
import android.graphics.Rect;
import android.graphics.drawable.Drawable;
import android.view.Gravity;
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
    private LinearLayout root, navigation;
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
        if(a.getActionBar()!=null)a.getActionBar().hide();
        root=new LinearLayout(a);root.setOrientation(LinearLayout.VERTICAL);root.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        root.setBackgroundColor(palette.canvas(dark));
        scroll.setFillViewport(true);scroll.setVerticalScrollBarEnabled(false);scroll.setBackgroundColor(palette.canvas(dark));
        if(Build.VERSION.SDK_INT>=30){
            a.getWindow().setDecorFitsSystemWindows(false);
            android.view.WindowInsetsController controller=a.getWindow().getInsetsController();
            if(controller!=null){
                int flags=android.view.WindowInsetsController.APPEARANCE_LIGHT_STATUS_BARS|android.view.WindowInsetsController.APPEARANCE_LIGHT_NAVIGATION_BARS;
                controller.setSystemBarsAppearance(dark?0:flags,flags);
            }
        }
        area.setOrientation(LinearLayout.VERTICAL);area.setLayoutDirection(View.LAYOUT_DIRECTION_RTL);
        int pad=dp(16);area.setPadding(pad,dp(10),pad,dp(20));
        root.setOnApplyWindowInsetsListener((v,insets)->{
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
        scroll.addView(area);
        root.addView(scroll,new LinearLayout.LayoutParams(-1,0,1f));a.setContentView(root);root.requestApplyInsets();
    }
    void text(TextView t){t.setTextSize(15);t.setTextColor(palette.ink(dark));t.setTypeface(Typeface.create("sans-serif",Typeface.NORMAL));t.setIncludeFontPadding(false);t.setLineSpacing(dp(3),1f);t.setGravity(Gravity.START|Gravity.CENTER_VERTICAL);t.setPadding(dp(2),dp(7),dp(2),dp(7));}
    void title(TextView t){text(t);t.setTextSize(23);t.setTypeface(Typeface.create("sans-serif",Typeface.BOLD));}
    int muted(){return dark?0xFFB9C7D8:0xFF526477;}
    int divider(){return dark?0xFF415165:0xFFDCE4EC;}
    void caption(TextView t){text(t);t.setTextSize(13);t.setTextColor(muted());}
    void status(TextView t){caption(t);t.setPadding(dp(12),dp(10),dp(12),dp(10));t.setBackground(surface(palette.surface(dark),divider(),12));}
    void button(Button b){
        b.setAllCaps(false);b.setTextSize(15);b.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL));b.setTextColor(0xFFFFFFFF);b.setMinHeight(dp(48));b.setMinimumHeight(dp(48));b.setStateListAnimator(null);
        b.setPadding(dp(16),dp(10),dp(16),dp(10));
        b.setBackground(new RippleDrawable(ColorStateList.valueOf(0x44FFFFFF),surface(palette.nav,0,12),null));
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.bottomMargin=dp(8);b.setLayoutParams(lp);
    }
    void secondary(Button b){
        button(b);
        b.setTextColor(palette.ink(dark));
        b.setBackground(new RippleDrawable(ColorStateList.valueOf(0x22648099),
                surface(palette.surface(dark),divider(),12),null));
    }
    void input(EditText e){
        e.setTextSize(16);e.setTextColor(palette.ink(dark));e.setHintTextColor(dark?0xFFBAC5D4:0xFF536476);
        e.setMinHeight(dp(50));e.setPadding(dp(14),dp(10),dp(14),dp(10));e.setBackground(surface(palette.surface(dark),divider(),12));
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.bottomMargin=dp(10);e.setLayoutParams(lp);
    }
    void spinner(Spinner s){s.setMinimumHeight(dp(48));s.setPadding(dp(10),0,dp(10),0);s.setBackground(surface(palette.surface(dark),divider(),12));}
    void feedback(View v){v.performHapticFeedback(HapticFeedbackConstants.KEYBOARD_TAP);}
    TextView label(LinearLayout host,String value,boolean subdued){
        TextView t=new TextView(a);t.setText(value);if(subdued)caption(t);else text(t);host.addView(t);return t;
    }
    void section(LinearLayout host,String value){
        TextView t=label(host,value,false);t.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL));t.setTextSize(17);
        t.setPadding(0,dp(18),0,dp(9));
        if(Build.VERSION.SDK_INT>=28)t.setAccessibilityHeading(true);
    }
    LinearLayout panel(LinearLayout host){
        LinearLayout box=new LinearLayout(a);box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(14),dp(12),dp(14),dp(12));box.setBackground(surface(palette.surface(dark),divider(),16));
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.bottomMargin=dp(10);host.addView(box,lp);return box;
    }
    void brand(LinearLayout area){
        LinearLayout row=new LinearLayout(a);row.setOrientation(LinearLayout.HORIZONTAL);row.setGravity(Gravity.CENTER_VERTICAL);
        ImageView mark=new ImageView(a);mark.setImageResource(R.mipmap.madar_launcher);mark.setScaleType(ImageView.ScaleType.FIT_CENTER);
        mark.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        LinearLayout.LayoutParams icon=new LinearLayout.LayoutParams(dp(40),dp(40));icon.setMarginEnd(dp(10));row.addView(mark,icon);
        TextView name=new TextView(a);name.setText("مدار");title(name);name.setTextSize(22);name.setPadding(0,0,0,0);
        row.addView(name,new LinearLayout.LayoutParams(0,-2,1f));
        TextView identity=new TextView(a);identity.setText("MADAR");caption(identity);identity.setLetterSpacing(.12f);identity.setTextDirection(View.TEXT_DIRECTION_LTR);
        row.addView(identity,new LinearLayout.LayoutParams(-2,-2));
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,dp(56));lp.bottomMargin=dp(8);area.addView(row,lp);
    }
    void row(LinearLayout host,String key,String value){
        LinearLayout r=new LinearLayout(a);r.setOrientation(LinearLayout.HORIZONTAL);r.setGravity(Gravity.CENTER_VERTICAL);
        TextView k=new TextView(a);k.setText(key);caption(k);r.addView(k,new LinearLayout.LayoutParams(0,-2,1f));
        TextView v=new TextView(a);v.setText(value);text(v);v.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL));
        v.setGravity(Gravity.END|Gravity.CENTER_VERTICAL);v.setPadding(dp(8),dp(8),0,dp(8));r.addView(v,new LinearLayout.LayoutParams(0,-2,1f));
        host.addView(r,new LinearLayout.LayoutParams(-1,-2));
    }
    void action(LinearLayout host,String name,String description,Runnable run){
        LinearLayout card=new LinearLayout(a);card.setOrientation(LinearLayout.HORIZONTAL);card.setGravity(Gravity.CENTER_VERTICAL);
        card.setPadding(dp(14),dp(10),dp(14),dp(10));card.setMinimumHeight(dp(64));card.setBackground(new RippleDrawable(
                ColorStateList.valueOf(0x225B8AB0),surface(palette.surface(dark),divider(),14),null));
        LinearLayout labels=new LinearLayout(a);labels.setOrientation(LinearLayout.VERTICAL);
        TextView t=label(labels,name,false);t.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL));t.setPadding(0,dp(3),0,dp(3));
        if(description!=null&&!description.isEmpty()){TextView detail=label(labels,description,true);detail.setPadding(0,dp(2),0,dp(3));}
        card.addView(labels,new LinearLayout.LayoutParams(0,-2,1f));
        TextView arrow=new TextView(a);arrow.setText("‹");arrow.setTextSize(26);arrow.setTextColor(muted());arrow.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        card.addView(arrow,new LinearLayout.LayoutParams(dp(24),-2));
        card.setFocusable(true);card.setContentDescription(name+(description==null||description.isEmpty()?"":"، "+description));
        labels.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
        card.setOnClickListener(v->{feedback(v);run.run();});
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.bottomMargin=dp(8);host.addView(card,lp);
    }
    void hero(LinearLayout host,String key,String value,String detail){
        LinearLayout box=new LinearLayout(a);box.setOrientation(LinearLayout.VERTICAL);box.setPadding(dp(18),dp(16),dp(18),dp(16));
        box.setBackground(surface(palette.nav,0,18));
        TextView k=label(box,key,false);k.setTextColor(0xFFE7EDF5);k.setTextSize(14);
        TextView v=label(box,value,false);v.setTextColor(0xFFFFFFFF);v.setTextSize(29);v.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL));
        TextView d=label(box,detail,true);d.setTextColor(0xFFD9E7F4);d.setTextSize(12);
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.bottomMargin=dp(10);host.addView(box,lp);
    }
    void metrics(LinearLayout host,String firstLabel,String firstValue,String secondLabel,String secondValue){
        LinearLayout row=new LinearLayout(a);row.setOrientation(LinearLayout.HORIZONTAL);
        String[] labels={firstLabel,secondLabel};String[] values={firstValue,secondValue};
        for(int i=0;i<2;i++){
            LinearLayout box=new LinearLayout(a);box.setOrientation(LinearLayout.VERTICAL);box.setPadding(dp(14),dp(12),dp(14),dp(14));
            box.setBackground(surface(palette.surface(dark),divider(),16));
            TextView k=label(box,labels[i],true);k.setPadding(0,0,0,dp(7));
            TextView v=label(box,values[i],false);v.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL));v.setTextSize(22);v.setPadding(0,0,0,0);
            LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(0,-2,1f);if(i==0)lp.setMarginEnd(dp(8));row.addView(box,lp);
        }
        LinearLayout.LayoutParams lp=new LinearLayout.LayoutParams(-1,-2);lp.bottomMargin=dp(8);host.addView(row,lp);
    }
    interface TabListener{void select(int index);}
    void clearNavigation(){if(navigation!=null&&root!=null){root.removeView(navigation);navigation=null;}}
    void navigation(String[] labels,String[] icons,int selected,TabListener listener){
        clearNavigation();navigation=new LinearLayout(a);navigation.setOrientation(LinearLayout.HORIZONTAL);navigation.setGravity(Gravity.CENTER);
        navigation.setPadding(dp(5),dp(6),dp(5),dp(6));navigation.setBackgroundColor(palette.surface(dark));
        navigation.setElevation(dp(6));
        for(int i=0;i<labels.length;i++){
            final int index=i;boolean active=i==selected;
            Button item=new Button(a);item.setAllCaps(false);item.setText(labels[i]);item.setTextSize(12);
            item.setTypeface(Typeface.create("sans-serif-medium",Typeface.NORMAL));item.setSelected(active);
            int ink=active?palette.focus(dark):muted();item.setTextColor(ink);
            item.setPadding(dp(2),dp(5),dp(2),dp(5));item.setMinWidth(0);item.setMinimumWidth(0);item.setMinHeight(dp(62));
            item.setGravity(Gravity.CENTER);item.setStateListAnimator(null);item.setBackground(new RippleDrawable(
                    ColorStateList.valueOf(0x225B8AB0),surface(active?palette.canvas(dark):palette.surface(dark),0,13),null));
            Drawable icon=new NavIcon(icons[i],ink);icon.setBounds(0,0,dp(22),dp(22));item.setCompoundDrawables(null,icon,null,null);
            item.setCompoundDrawablePadding(dp(4));item.setContentDescription(labels[i]+(active?"، محدد":""));
            item.setOnClickListener(v->{feedback(v);listener.select(index);});navigation.addView(item,new LinearLayout.LayoutParams(0,-2,1f));
        }
        root.addView(navigation,new LinearLayout.LayoutParams(-1,-2));
    }
    private final class NavIcon extends Drawable{
        private final String kind;private final Paint paint=new Paint(Paint.ANTI_ALIAS_FLAG);
        NavIcon(String kind,int color){this.kind=kind;paint.setColor(color);paint.setStrokeWidth(1.7f);paint.setStrokeCap(Paint.Cap.ROUND);paint.setStrokeJoin(Paint.Join.ROUND);paint.setStyle(Paint.Style.STROKE);}
        @Override public void draw(Canvas c){Rect b=getBounds();c.save();c.translate(b.left,b.top);c.scale(b.width()/24f,b.height()/24f);
            switch(kind){
                case "home":{Path p=new Path();p.moveTo(3,10);p.lineTo(12,3);p.lineTo(21,10);p.lineTo(21,21);p.lineTo(15,21);p.lineTo(15,14);p.lineTo(9,14);p.lineTo(9,21);p.lineTo(3,21);p.close();c.drawPath(p,paint);break;}
                case "customers":c.drawCircle(12,8,4,paint);c.drawRoundRect(4,14,20,21,3,3,paint);break;
                case "sales":c.drawRoundRect(5,3,19,21,2,2,paint);c.drawLine(8,8,16,8,paint);c.drawLine(8,12,16,12,paint);c.drawLine(8,16,13,16,paint);break;
                case "finance":c.drawRoundRect(3,5,21,20,3,3,paint);c.drawLine(4,10,20,10,paint);c.drawLine(7,15,11,15,paint);break;
                case "stock":{Path q=new Path();q.moveTo(12,3);q.lineTo(21,8);q.lineTo(21,17);q.lineTo(12,22);q.lineTo(3,17);q.lineTo(3,8);q.close();c.drawPath(q,paint);c.drawLine(3,8,12,13,paint);c.drawLine(21,8,12,13,paint);c.drawLine(12,13,12,22,paint);break;}
                default:c.drawCircle(5,12,1.3f,paint);c.drawCircle(12,12,1.3f,paint);c.drawCircle(19,12,1.3f,paint);
            }c.restore();}
        @Override public void setAlpha(int alpha){paint.setAlpha(alpha);}
        @Override public void setColorFilter(ColorFilter filter){paint.setColorFilter(filter);}
        @Override public int getOpacity(){return PixelFormat.TRANSLUCENT;}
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

