package com.madar.field;

import java.net.URLEncoder;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashSet;
import java.util.Set;

/** Dedicated read/command surface for the verified warehouse overlay, not a new membership role. */
final class WarehouseWorkspace {
    static final int LIMIT=50;
    private static final String[] SECTIONS={"stock","reps","transfers"};
    private static final Set<String> COMMANDS=Collections.unmodifiableSet(new HashSet<>(Arrays.asList("stock_issue","stock_approve","stock_reject")));
    private WarehouseWorkspace(){}
    static boolean supports(String role,String workspace){return "accountant".equals(role)&&"warehouse".equals(workspace);}
    static boolean office(String role,String workspace){return (workspace==null||workspace.isEmpty())&&OfficeWorkspace.supports(role);}
    static String section(int index){if(index<0||index>=SECTIONS.length)throw new IllegalArgumentException("invalid_warehouse_section");return SECTIONS[index];}
    static String path(String company){return "/companies/"+BusinessIntent.canonical(company)+"/mobile/warehouse";}
    static String query(String section,int page,String search){
        if(!Arrays.asList(SECTIONS).contains(section)||page<1||page>10000||search==null||search.length()>120)
            throw new IllegalArgumentException("invalid_warehouse_filter");
        try{return "section="+section+"&page="+page+"&search="+URLEncoder.encode(search.trim(),"UTF-8");}
        catch(java.io.UnsupportedEncodingException impossible){throw new IllegalStateException(impossible);}
    }
    static boolean matches(String company,String account,String actualCompany,String actualAccount,String role,String workspace){
        return supports(role,workspace)&&ReturnWorkspace.matches(company,account,"accountant",actualCompany,actualAccount,role);
    }
    static boolean actions(Set<String> proposed){return proposed!=null&&(proposed.isEmpty()||COMMANDS.equals(proposed));}
    static long available(long stock,long reserved,long reported){
        if(stock<0||reserved<0||reserved>stock||stock-reserved!=reported)throw new IllegalArgumentException("invalid_warehouse_stock");
        return reported;
    }
    static long maxIssue(long available){return Math.min(10000,Math.max(0,available));}
    static String status(String state){
        switch(state){
            case "pending":return "بانتظار الاعتماد";
            case "posted":return "مرحّل";
            case "in_transit":return "في الطريق";
            case "partial":return "استلام جزئي";
            case "closed":return "مغلق";
            case "rejected":return "مرفوض";
            default:throw new IllegalArgumentException("invalid_warehouse_state");
        }
    }
}
