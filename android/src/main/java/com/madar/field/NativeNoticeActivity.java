package com.madar.field;

import android.app.Activity;
import android.os.Bundle;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Button;
import org.json.JSONObject;

/** Authenticated detail deep link; no sensitive content from provider payload. */
public final class NativeNoticeActivity extends Activity {
    private final java.util.concurrent.ExecutorService io=java.util.concurrent.Executors.newSingleThreadExecutor();
    @Override protected void onCreate(Bundle b){
        super.onCreate(b);
        LinearLayout layout=new LinearLayout(this);layout.setOrientation(LinearLayout.VERTICAL);layout.setPadding(24,24,24,24);
        TextView text=new TextView(this);text.setText("جارٍ التحقق من صلاحية الإشعار…");layout.addView(text);
        Button back=new Button(this);back.setText("رجوع");back.setOnClickListener(v->finish());layout.addView(back);setContentView(layout);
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
