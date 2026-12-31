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
    // Only use the compact field home for one positively authorized company.
    // Mixed-role/multi-company accounts retain the existing explicit company selector.
    static boolean singleFieldHome(boolean online,int count,String role,String account,String company,String tiedCompany){
        if(!online||count!=1||!"rep".equals(role)||account==null||account.isEmpty())return false;
        try{java.util.UUID id=BusinessIntent.canonical(company);
            return tiedCompany==null||tiedCompany.isEmpty()||id.toString().equals(tiedCompany);
        }catch(RuntimeException invalid){return false;}
    }
    static String[] fieldLabels(){return new String[]{"يومي","عملائي","عمليات","عهدتي","المزيد"};}
    static String[] fieldSections(){return new String[]{"home","customers","sales","stock","more"};}
    static String fieldDestination(int index){
        String[] sections=fieldSections();
        if(index<0||index>=sections.length)throw new IllegalArgumentException("invalid_field_destination");
        return sections[index];
    }
    private static String normalized(String value){
        return Normalizer.normalize(value,Normalizer.Form.NFKD)
            .replaceAll("\\p{M}","")
            .replace("\u0640","").replace('أ','ا').replace('إ','ا').replace('آ','ا')
            .trim().toLowerCase(Locale.ROOT);
    }
    static boolean matches(String item,String query){return normalized(item).contains(normalized(query));}
}
