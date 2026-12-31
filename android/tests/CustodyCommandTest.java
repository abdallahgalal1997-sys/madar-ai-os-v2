package com.madar.field;
import java.util.*;
public final class CustodyCommandTest {
    static void check(boolean ok){if(!ok)throw new AssertionError("custody contract");}
    public static void main(String[] args)throws Exception{
        String company=UUID.randomUUID().toString(),account=UUID.randomUUID().toString(),product=UUID.randomUUID().toString(),ref=UUID.randomUUID().toString();
        ReturnCommand.Scope scope=new ReturnCommand.Scope("https://example.org",account,company);
        CustodyCommand cmd=new CustodyCommand(scope,UUID.randomUUID(),"stock_return","",account,product,2,"");
        check(cmd.allowed("rep",Set.of("stock_return")));check(!cmd.allowed("rep",Set.of()));
        check("return".equals(cmd.body().get("direction")));check(cmd.accepts(ref,"pending",null,null,null));
        CustodyCommand.Pending saved=new CustodyCommand.Pending(cmd,0).nextAttempt();
        CustodyCommand.Pending decoded=CustodyCommand.Pending.decode(scope,saved.encode());
        check(decoded.attempts==1&&decoded.command.key.equals(cmd.key)&&decoded.command.body().equals(cmd.body()));
        try{CustodyCommand.Pending.decode(new ReturnCommand.Scope("https://example.org",UUID.randomUUID().toString(),company),saved.encode());throw new AssertionError("cross account");}catch(IllegalArgumentException expected){}
        CustodyCommand receive=new CustodyCommand(scope,UUID.randomUUID(),"stock_receive",ref,"","",1,"");
        check(receive.accepts(ref,"partial",1L,0L,1L));check(!receive.accepts(ref,"partial",0L,0L,1L));
        check(!receive.allowed("accountant",Set.of("stock_receive")));check(!receive.accepts(UUID.randomUUID().toString(),"posted",1L,0L,0L));
        check(CustodyCommand.definiteRejection(1,409,"insufficient_custody"));check(!CustodyCommand.definiteRejection(2,409,"insufficient_custody"));
        CustodyCommand cash=new CustodyCommand(scope,UUID.randomUUID(),"cash_request","","","",1234,"");
        check(cash.path().endsWith("/handovers")&&cash.body().get("amount").equals(1234L));check(cash.accepts(ref,"pending",null,null,null));
    }
}
