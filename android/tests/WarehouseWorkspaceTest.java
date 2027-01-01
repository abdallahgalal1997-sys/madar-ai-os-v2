package com.madar.field;
import java.util.Set;

public final class WarehouseWorkspaceTest {
    private static void check(boolean valid){if(!valid)throw new AssertionError();}
    private static void reject(Runnable test){try{test.run();throw new AssertionError("expected rejection");}catch(IllegalArgumentException expected){}}
    public static void main(String[] args){
        String company="11111111-1111-4111-8111-111111111111",account="22222222-2222-4222-8222-222222222222";
        check(WarehouseWorkspace.supports("accountant","warehouse"));
        check(!WarehouseWorkspace.supports("rep","warehouse")&&!WarehouseWorkspace.supports("owner","warehouse"));
        check(WarehouseWorkspace.office("accountant","")&&WarehouseWorkspace.office("owner",""));
        check(!WarehouseWorkspace.office("accountant","warehouse")&&!WarehouseWorkspace.office("accountant","unknown"));
        check(WarehouseWorkspace.matches(company,account,company,account,"accountant","warehouse"));
        check(!WarehouseWorkspace.matches(company,account,account,account,"accountant","warehouse"));
        check(!WarehouseWorkspace.matches(company,account,company,account,"accountant",""));
        check(WarehouseWorkspace.path(company).equals("/companies/"+company+"/mobile/warehouse"));
        check(WarehouseWorkspace.query("stock",2,"A&B").equals("section=stock&page=2&search=A%26B"));
        check(WarehouseWorkspace.query("reps",1,"عميل").contains("%D8"));
        reject(()->WarehouseWorkspace.query("finance",1,""));
        reject(()->WarehouseWorkspace.query("reps",0,""));
        reject(()->WarehouseWorkspace.query("reps",1,"x".repeat(121)));
        check(WarehouseWorkspace.actions(Set.of("stock_issue","stock_approve","stock_reject")));
        check(WarehouseWorkspace.actions(Set.of()));
        check(!WarehouseWorkspace.actions(Set.of("cash_approve"))&&!WarehouseWorkspace.actions(Set.of("stock_issue")));
        check(WarehouseWorkspace.available(10,3,7)==7&&WarehouseWorkspace.maxIssue(7)==7);
        check(WarehouseWorkspace.maxIssue(11000)==10000);
        reject(()->WarehouseWorkspace.available(10,3,8));
        reject(()->WarehouseWorkspace.available(2,3,0));
        check(WarehouseWorkspace.status("pending").contains("الاعتماد"));
        reject(()->WarehouseWorkspace.status("invented"));
        System.out.println("Warehouse workspace contract passed");
    }
}
