package com.madar.field;

import android.app.AlertDialog;
import android.content.Context;
import android.text.Editable;
import android.text.TextWatcher;
import android.widget.ArrayAdapter;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ListView;
import android.widget.Spinner;
import android.widget.SpinnerAdapter;
import java.util.ArrayList;

/** Search is presentation only: selection remains the original adapter index. */
final class MadarSearchSpinner extends Spinner {
    private AlertDialog dialog;
    MadarSearchSpinner(Context context){super(context);}
    @Override public boolean performClick(){
        SpinnerAdapter source=getAdapter();
        if(source==null||source.getCount()<8)return super.performClick();
        Context context=getContext();
        LinearLayout panel=new LinearLayout(context);panel.setOrientation(LinearLayout.VERTICAL);
        int padding=Math.round(16*getResources().getDisplayMetrics().density);
        panel.setPadding(padding,padding,padding,0);
        EditText search=new EditText(context);search.setSingleLine(true);search.setHint("بحث");search.setContentDescription("بحث في القائمة");
        panel.addView(search,new LinearLayout.LayoutParams(-1,-2));
        ListView list=new ListView(context);int height=Math.round(Math.min(320,getResources().getDisplayMetrics().heightPixels/getResources().getDisplayMetrics().density*.40f)*getResources().getDisplayMetrics().density);
        panel.addView(list,new LinearLayout.LayoutParams(-1,height));
        ArrayList<String> options=new ArrayList<>();ArrayList<Integer> original=new ArrayList<>();
        ArrayAdapter<String> filtered=new ArrayAdapter<>(context,android.R.layout.simple_list_item_1,options);list.setAdapter(filtered);
        Runnable update=()->{
            options.clear();original.clear();String query=search.getText().toString();
            for(int i=0;i<source.getCount();i++){String label=String.valueOf(source.getItem(i));if(NativeWorkspacePresentation.matches(label,query)){options.add(label);original.add(i);}}
            filtered.notifyDataSetChanged();
        };
        search.addTextChangedListener(new TextWatcher(){
            public void beforeTextChanged(CharSequence s,int start,int count,int after){}
            public void onTextChanged(CharSequence s,int start,int before,int count){update.run();}
            public void afterTextChanged(Editable s){}
        });
        dialog=new AlertDialog.Builder(context).setTitle("اختيار").setView(panel).setNegativeButton("إلغاء",null).create();
        dialog.setOnDismissListener(d->dialog=null);
        list.setOnItemClickListener((parent,view,position,id)->{if(getAdapter()==source&&position<original.size())setSelection(original.get(position));if(dialog!=null)dialog.dismiss();});
        update.run();dialog.show();return true;
    }
    @Override protected void onDetachedFromWindow(){if(dialog!=null)dialog.dismiss();super.onDetachedFromWindow();}
}
