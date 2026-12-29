package com.madar.field;

/** An online read-only projection; financial decisions still belong to the server. */
final class ReturnWorkspace {
    static final int LIMIT=100;
    private ReturnWorkspace() {}
    static boolean supports(String role) {
        return "owner".equals(role)||"accountant".equals(role)||"rep".equals(role);
    }
    static String path(String company,String role) {
        if(!supports(role))throw new IllegalArgumentException("return_scope_denied");
        return "/companies/"+BusinessIntent.canonical(company)+"/mobile/returns-context";
    }
    static boolean matches(String company,String account,String role,String responseCompany,String responseAccount,String responseRole){
        return supports(role)&&company.equals(responseCompany)&&account.equals(responseAccount)&&role.equals(responseRole);
    }
    static String status(String value){
        switch(value){
            case "pending":return "بانتظار الاعتماد";
            case "approved":return "بانتظار الاستلام";
            case "received":return "تم الاستلام والترحيل";
            case "rejected":return "مرفوض";
            default:throw new IllegalArgumentException("invalid_return_status");
        }
    }
    static String effect(String value){
        status(value);
        return "received".equals(value)?"القيمة المرحّلة إلى حساب العميل":
                "rejected".equals(value)?"قيمة الطلب المرفوض · غير مرحّلة":"قيمة الطلب · غير مرحّلة";
    }
    static long quantity(Object value){
        long q=amount(value);
        if(q<=0)throw new IllegalArgumentException("invalid_return_quantity");
        return q;
    }
    static long amount(Object value){
        long q;
        try{q=OfficeWorkspace.minor(value);}catch(ArithmeticException invalid){throw new IllegalArgumentException("invalid_return_amount",invalid);}
        if(q<0)throw new IllegalArgumentException("invalid_return_amount");
        return q;
    }
    static long sellable(Object value,long total){
        long q=amount(value);
        if(q>total)throw new IllegalArgumentException("invalid_sellable_quantity");
        return q;
    }
    static boolean includes(String search,String value){
        return value.toLowerCase(java.util.Locale.ROOT).contains(search.toLowerCase(java.util.Locale.ROOT).trim());
    }
}
