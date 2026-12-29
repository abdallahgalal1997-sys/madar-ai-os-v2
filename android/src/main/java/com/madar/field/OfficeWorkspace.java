package com.madar.field;

import java.math.BigDecimal;

/** Only existing authenticated GET contracts; no field mutations or cached office data. */
final class OfficeWorkspace {
    private OfficeWorkspace() {}
    static boolean supports(String role) { return "owner".equals(role)||"accountant".equals(role); }
    static String path(String company,String role,String resource) {
        if(!supports(role)||!("/live-summary".equals(resource)||"/finance-receivables".equals(resource)))
            throw new IllegalArgumentException("office_scope_denied");
        return "/companies/"+BusinessIntent.canonical(company)+resource;
    }
    static boolean same(String origin,String account,String cookie,String otherOrigin,String otherAccount,String otherCookie) {
        return origin.equals(otherOrigin)&&account.equals(otherAccount)&&cookie.equals(otherCookie);
    }
    static long minor(Object value) {
        if(!(value instanceof Number)&&!(value instanceof String))throw new IllegalArgumentException("invalid_amount");
        return new BigDecimal(value.toString()).longValueExact();
    }
    static String money(long minor) { return BigDecimal.valueOf(minor,2).toPlainString(); }
}
