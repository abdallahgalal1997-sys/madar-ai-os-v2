package com.madar.field;

import java.text.Normalizer;
import java.util.Locale;

/** Role-derived navigation and display-only local search, independent of server mutations. */
final class NativeWorkspacePresentation {
    private NativeWorkspacePresentation(){}
    static String[] labels(String role){
        if("owner".equals(role))return new String[]{"الرئيسية","المبيعات","الحسابات","المخزون","المزيد"};
        if("accountant".equals(role))return new String[]{"الرئيسية","الحسابات","المبيعات","المزيد"};
        throw new IllegalArgumentException("office_scope_denied");
    }
    static String[] sections(String role){
        if("owner".equals(role))return new String[]{"home","sales","finance","stock","more"};
        if("accountant".equals(role))return new String[]{"home","finance","sales","more"};
        throw new IllegalArgumentException("office_scope_denied");
    }
    private static String normalized(String value){
        return Normalizer.normalize(value,Normalizer.Form.NFKD)
            .replaceAll("\\p{M}","")
            .replace("\u0640","").replace('أ','ا').replace('إ','ا').replace('آ','ا')
            .trim().toLowerCase(Locale.ROOT);
    }
    static boolean matches(String item,String query){return normalized(item).contains(normalized(query));}
}
