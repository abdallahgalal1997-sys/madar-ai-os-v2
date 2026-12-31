package com.madar.field;

public final class CustomerWorkspaceTest {
    private static int checks;
    private static void check(boolean value){checks++;if(!value)throw new AssertionError("check "+checks);}
    private static void denied(Runnable body){checks++;try{body.run();throw new AssertionError("expected denial "+checks);}catch(IllegalArgumentException|ArithmeticException expected){}}
    public static void main(String[] args){
        String company="00000000-0000-4000-8000-000000000001",customer="00000000-0000-4000-8000-000000000002",rep="00000000-0000-4000-8000-000000000003";
        for(String role:new String[]{"owner","accountant","rep"}){
            check(CustomerWorkspace.directory(company,role).equals("/companies/"+company+"/customers"));
            check(CustomerWorkspace.account(company,role,customer).equals("/companies/"+company+"/customers/"+customer+"/account"));
        }
        for(String role:new String[]{"store","platform","admin","",null})denied(()->CustomerWorkspace.directory(company,role));
        denied(()->CustomerWorkspace.account(company,"owner","../customers"));
        denied(()->CustomerWorkspace.directory("../other","owner"));
        check(CustomerWorkspace.businessContext(company,"rep").endsWith("/mobile/business-context"));
        denied(()->CustomerWorkspace.businessContext(company,"owner"));
        denied(()->CustomerWorkspace.businessContext(company,"accountant"));
        CustomerWorkspace.requireCustomer(customer,customer,"rep",rep,rep);
        denied(()->CustomerWorkspace.requireCustomer(customer,customer,"rep","",rep));
        denied(()->CustomerWorkspace.requireCustomer(customer,company,"owner",rep,rep));
        CustomerWorkspace.requireCustomer(customer,customer,"owner","",rep);
        CustomerWorkspace.requirePreset(company,company,customer,customer,"collection","collection");
        denied(()->CustomerWorkspace.requirePreset(company,customer,customer,customer,"order","order"));
        denied(()->CustomerWorkspace.requirePreset(company,company,customer,rep,"order","order"));
        denied(()->CustomerWorkspace.requirePreset(company,company,customer,customer,"order","collection"));
        denied(()->CustomerWorkspace.requirePreset(company,company,customer,customer,"prospect","prospect"));
        long owed=CustomerWorkspace.next(0,10000,0,10000);
        owed=CustomerWorkspace.next(owed,0,500,9500);
        owed=CustomerWorkspace.next(owed,0,10000,-500);
        CustomerWorkspace.closing(owed,-500);
        check(CustomerWorkspace.preceding(-500,0,10000)==9500);
        check(CustomerWorkspace.absoluteMoney(-500).equals("5.00 ج.م"));
        check(CustomerWorkspace.signedMoney(9500).equals("95.00 ج.م"));
        check(CustomerWorkspace.absoluteMoney(Long.MIN_VALUE).equals("92233720368547758.08 ج.م"));
        denied(()->CustomerWorkspace.next(0,100,0,99));
        denied(()->CustomerWorkspace.next(0,-1,0,-1));
        denied(()->CustomerWorkspace.next(Long.MAX_VALUE,1,0,Long.MIN_VALUE));
        denied(()->CustomerWorkspace.closing(9500,0));
        check(CustomerWorkspace.date("2026-12-31T22:30:00Z").startsWith("2027-01-01"));
        check(CustomerWorkspace.date(null).equals("تاريخ غير مسجل"));
        check(CustomerWorkspace.date("bad").equals("توقيت غير متاح"));
        check(CustomerWorkspace.contextual("order")&&CustomerWorkspace.contextual("collection")&&CustomerWorkspace.contextual("followup"));
        check(!CustomerWorkspace.contextual("visit")&&!CustomerWorkspace.contextual("prospect")&&!CustomerWorkspace.contextual(null));
        System.out.println("CustomerWorkspaceTest: "+checks+" exact path/scope/accounting checks passed");
    }
}
