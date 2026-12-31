package com.madar.field;

import java.math.BigDecimal;
import java.time.OffsetDateTime;
import java.time.ZoneId;
import java.time.format.DateTimeFormatter;
import java.util.Locale;

/** Existing scoped customer GETs and exact, display-only accounting contracts. */
final class CustomerWorkspace {
    private CustomerWorkspace(){}
    static boolean supports(String role){return OfficeWorkspace.supports(role)||"rep".equals(role);}
    static boolean contextual(String kind){return "order".equals(kind)||"collection".equals(kind)||"followup".equals(kind);}
    static String directory(String company,String role){
        if(!supports(role))throw new IllegalArgumentException("customer_scope_denied");
        return "/companies/"+BusinessIntent.canonical(company)+"/customers";
    }
    static String account(String company,String role,String customer){
        return directory(company,role)+"/"+BusinessIntent.canonical(customer)+"/account";
    }
    static String businessContext(String company,String role){
        if(!"rep".equals(role))throw new IllegalArgumentException("customer_scope_denied");
        return "/companies/"+BusinessIntent.canonical(company)+"/mobile/business-context";
    }
    static void requireCustomer(String expected,String actual,String role,String rep,String account){
        if(!BusinessIntent.canonical(expected).equals(BusinessIntent.canonical(actual))||!supports(role)
                ||("rep".equals(role)&&(!account.equals(rep)||account.isEmpty())))
            throw new IllegalArgumentException("customer_scope_denied");
    }
    static void requirePreset(String company,String currentCompany,String customer,String currentCustomer,String kind,String currentKind){
        if(!contextual(kind)||!kind.equals(currentKind)||!BusinessIntent.canonical(company).equals(BusinessIntent.canonical(currentCompany))
                ||!BusinessIntent.canonical(customer).equals(BusinessIntent.canonical(currentCustomer)))
            throw new IllegalArgumentException("context_mismatch");
    }
    static long next(long before,long debit,long credit,long supplied){
        if(debit<0||credit<0||Math.subtractExact(Math.addExact(before,debit),credit)!=supplied)
            throw new IllegalArgumentException("invalid_ledger");
        return supplied;
    }
    static void closing(long calculated,long reported){
        if(calculated!=reported)throw new IllegalArgumentException("invalid_ledger");
    }
    static long preceding(long after,long debit,long credit){
        if(debit<0||credit<0)throw new IllegalArgumentException("invalid_ledger");
        return Math.addExact(Math.subtractExact(after,debit),credit);
    }
    static String direction(long minor){return minor>0?"مستحق على العميل":minor<0?"رصيد دائن للعميل":"الرصيد الحالي";}
    static String absoluteMoney(long amount){return BigDecimal.valueOf(amount,2).abs().toPlainString()+" ج.م";}
    static String signedMoney(long amount){return OfficeWorkspace.money(amount)+" ج.م";}
    static String date(String value){
        if(value==null||value.trim().isEmpty())return "تاريخ غير مسجل";
        try{return OffsetDateTime.parse(value).atZoneSameInstant(ZoneId.of("Africa/Cairo"))
                .format(DateTimeFormatter.ofPattern("yyyy-MM-dd • HH:mm",Locale.ROOT));}
        catch(RuntimeException invalid){return "توقيت غير متاح";}
    }
    static String tier(String value){
        switch(value){
            case "standard":return "سعر قياسي";
            case "wholesale":return "سعر جملة";
            case "retail":return "سعر تجزئة";
            default:return "فئة سعر غير متاحة";
        }
    }
    static String entryKind(String kind){
        switch(kind){
            case "invoice":return "فاتورة بيع";
            case "receipt":return "تحصيل";
            case "return":case "sale_return":return "مرتجع";
            case "opening":case "opening_balance":return "رصيد افتتاحي";
            case "refund":case "cash_refund":case "customer_refund":return "رد نقدي";
            case "adjustment":case "correction":return "تسوية / تصحيح";
            default:return kind.isEmpty()?"حركة حساب":kind;
        }
    }
}
