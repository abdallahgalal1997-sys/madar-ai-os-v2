package com.madar.field;

public final class OfficeWorkspaceTest {
    private static void check(boolean value) { if (!value) throw new AssertionError(); }
    private static void denied(Runnable action) {
        try { action.run(); } catch (IllegalArgumentException expected) { return; }
        throw new AssertionError("scope accepted");
    }
    public static void main(String[] args) {
        String company="11111111-2222-3333-4444-555555555555";
        check(OfficeWorkspace.supports("owner") && OfficeWorkspace.supports("accountant"));
        check(!OfficeWorkspace.supports("rep") && !OfficeWorkspace.supports("master") && !OfficeWorkspace.supports(null));
        check(OfficeWorkspace.path(company,"owner","/live-summary").equals("/companies/"+company+"/live-summary"));
        check(OfficeWorkspace.path(company,"accountant","/finance-receivables").endsWith("/finance-receivables"));
        denied(()->OfficeWorkspace.path(company,"rep","/live-summary"));
        denied(()->OfficeWorkspace.path(company,"owner","/mobile/business-command"));
        denied(()->OfficeWorkspace.path("../other","owner","/live-summary"));
        check(OfficeWorkspace.same("origin","account","cookie","origin","account","cookie"));
        check(!OfficeWorkspace.same("origin","account","cookie","origin","account","new"));
        check(!OfficeWorkspace.same("origin","account","cookie","different","account","cookie"));
        check(!OfficeWorkspace.same("origin","account","cookie","origin","other","cookie"));
        check(OfficeWorkspace.minor(12345L)==12345L);
        check(OfficeWorkspace.minor("12345")==12345L);
        try{OfficeWorkspace.minor("1.5");throw new AssertionError("fraction accepted");}catch(ArithmeticException expected){}
        try{OfficeWorkspace.minor("9223372036854775808");throw new AssertionError("overflow accepted");}catch(ArithmeticException expected){}
        check(OfficeWorkspace.money(12345).equals("123.45"));
        check(OfficeWorkspace.money(-1).equals("-0.01"));
        check(OfficeWorkspace.money(0).equals("0.00"));
        System.out.println("Office role routes, scope and exact minor-unit formatting passed");
    }
}
