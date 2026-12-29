package com.madar.field;
public final class ReturnWorkspaceTest {
    private static void eq(Object a,Object b){if(!b.equals(a))throw new AssertionError(a+" != "+b);}
    private static void bad(Runnable r){try{r.run();}catch(IllegalArgumentException good){return;}throw new AssertionError("accepted invalid input");}
    public static void main(String[]args){
        String c="10000000-0000-4000-8000-000000000001",a="20000000-0000-4000-8000-000000000002";
        for(String role:new String[]{"owner","accountant","rep"}){
            eq(ReturnWorkspace.path(c,role),"/companies/"+c+"/mobile/returns-context");
            eq(ReturnWorkspace.matches(c,a,role,c,a,role),true);
        }
        bad(()->ReturnWorkspace.path(c,"guest"));
        bad(()->ReturnWorkspace.path("other/company","owner"));
        eq(ReturnWorkspace.matches(c,a,"rep",a,a,"rep"),false);
        eq(ReturnWorkspace.matches(c,a,"rep",c,c,"rep"),false);
        eq(ReturnWorkspace.matches(c,a,"rep",c,a,"owner"),false);
        eq(ReturnWorkspace.status("pending"),"بانتظار الاعتماد");
        eq(ReturnWorkspace.status("approved"),"بانتظار الاستلام");
        eq(ReturnWorkspace.status("received"),"تم الاستلام والترحيل");
        eq(ReturnWorkspace.status("rejected"),"مرفوض");
        bad(()->ReturnWorkspace.status("unknown"));
        eq(ReturnWorkspace.quantity(5),5L);
        bad(()->ReturnWorkspace.quantity(0));
        bad(()->ReturnWorkspace.quantity("1.5"));
        eq(ReturnWorkspace.amount(0),0L);
        bad(()->ReturnWorkspace.amount(-1));
        eq(ReturnWorkspace.sellable(0,2),0L);
        bad(()->ReturnWorkspace.sellable(3,2));
        eq(ReturnWorkspace.includes("  مدار ","شركة مدار"),true);
        eq(ReturnWorkspace.includes("ABC","abc"),true);
        eq(ReturnWorkspace.includes("missing","مدار"),false);
        System.out.println("Native returns: verified role/scope, status, quantities, amount and search checks");
    }
}
