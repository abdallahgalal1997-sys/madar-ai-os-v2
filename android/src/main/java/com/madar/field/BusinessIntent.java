package com.madar.field;

import java.nio.charset.StandardCharsets;
import java.util.UUID;

/** Scope and immutable command identifier, independent of Android runtime. */
final class BusinessIntent {
    final UUID origin, account, company, operation;
    final String kind;
    BusinessIntent(String server, String account, String company, String operation, String kind) {
        this.origin=UUID.nameUUIDFromBytes(("MADAR-business-origin-v1:"+server).getBytes(StandardCharsets.UTF_8));
        this.account=canonical(account);this.company=canonical(company);this.operation=canonical(operation);
        if (!("order".equals(kind)||"collection".equals(kind)||"followup".equals(kind)||"prospect".equals(kind)||"visit".equals(kind)))
            throw new IllegalArgumentException("invalid_business_kind");
        this.kind=kind;
    }
    static UUID canonical(String id) {
        UUID u=UUID.fromString(id);
        if (!u.toString().equals(id)) throw new IllegalArgumentException("invalid_scope");
        return u;
    }
    boolean accepts(String status,String operation,String account,String company,String kind,String result) {
        if (!"accepted".equals(status) || !this.operation.toString().equals(operation)
                || !this.account.toString().equals(account) || !this.company.toString().equals(company)
                || !this.kind.equals(kind)) return false;
        try { canonical(result);return true; } catch (RuntimeException e) {return false;}
    }
    static String disposition(int status) {
        if (status==401) return "AUTH";
        if (status==408 || status==425 || status==429 || status>=500 || status==0) return "PENDING";
        return "REVIEW";
    }
}
