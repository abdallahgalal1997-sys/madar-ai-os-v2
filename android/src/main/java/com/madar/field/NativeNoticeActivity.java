package com.madar.field;

import android.app.Activity;
import android.os.Bundle;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Button;
import android.widget.ScrollView;
import org.json.JSONObject;

/** Authenticated detail deep link; no sensitive content from provider payload. */
public final class NativeNoticeActivity extends Activity {
    private final java.util.concurrent.ExecutorService io=java.util.concurrent.Executors.newSingleThreadExecutor();
    @Override protected void onCreate(Bundle b){
        super.onCreate(b);
        MadarUnityUi unity=new MadarUnityUi(this);LinearLayout layout=new LinearLayout(this);ScrollView scroll=new ScrollView(this);unity.screen(scroll,layout);unity.brand(layout);
        TextView text=new TextView(this);text.setText("جارٍ التحقق من صلاحية الإشعار…");unity.status(text);layout.addView(text);
        Button back=new Button(this);back.setText("رجوع");unity.button(back);back.setOnClickListener(v->{unity.feedback(v);finish();});layout.addView(back);
        io.execute(()->{
            String message="لا يتوفر الإشعار لهذا الحساب.";
            try{
                String company=BusinessIntent.canonical(getIntent().getStringExtra("company")).toString();
                long event=getIntent().getLongExtra("event",-1);if(event<1)throw new IllegalArgumentException();
                FieldState state=new FieldState(this);JSONObject auth=state.read();String cookie=auth.getString("cookie");
                FieldApi api=new FieldApi(auth.getString("origin"));
                JSONObject row=api.request("/companies/"+company+"/notifications/"+event,null,cookie,null).body;
                if(row.getLong("id")==event&&row.optBoolean("active")&&cookie.equals(state.read().optString("cookie"))){
                    message="إشعار مدار\n"+row.optString("kind")+"\n"+row.optString("detail","")+"\n"+row.optString("created");
                }
            }catch(Exception ignored){}
            final String shown=message;runOnUiThread(()->{if(!isDestroyed())text.setText(shown);});
        });
    }
    @Override protected void onDestroy(){io.shutdownNow();super.onDestroy();}
}

