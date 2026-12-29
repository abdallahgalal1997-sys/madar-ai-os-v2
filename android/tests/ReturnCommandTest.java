package com.madar.field;
import java.util.*;
import javax.crypto.spec.SecretKeySpec;
public final class ReturnCommandTest {
    static void eq(Object a,Object b){if(!b.equals(a))throw new AssertionError(a+" != "+b);}
    static void bad(Runnable r){try{r.run();}catch(IllegalArgumentException expected){return;}throw new AssertionError("accepted invalid input");}
    public static void main(String[] args)throws Exception{
        String company="10000000-0000-4000-8000-000000000001",account="20000000-0000-4000-8000-000000000002";
        String original="30000000-0000-4000-8000-000000000003",result="40000000-0000-4000-8000-000000000004";
        ReturnCommand.Scope scope=new ReturnCommand.Scope("https://example.invalid",account,company);
        ReturnCommand req=new ReturnCommand(scope,UUID.randomUUID(),"request",original,2,-1,"");
        eq(req.path(),"/companies/"+company+"/orders/"+original+"/returns");
        eq(req.body(),Collections.singletonMap("qty",2L));
        eq(req.allowed("rep",true,false),true);
        eq(req.allowed("rep",false,false),false);
        eq(req.accepts(result,"pending",4750L,null),true);
        eq(req.accepts(result,"received",4750L,2L),false);
        eq(req.accepts("invalid","pending",0L,null),false);
        ReturnCommand recv=new ReturnCommand(scope,UUID.randomUUID(),"receive",result,1,4750,"main");
        eq(recv.path(),"/companies/"+company+"/returns/"+result+"/receive");
        eq(recv.allowed("rep",true,true),false);
        eq(recv.allowed("accountant",true,true),true);
        eq(recv.body().get("stock_destination"),"main");
        eq(recv.accepts(result,"received",4750L,1L),true);
        eq(recv.accepts(result,"received",4750L,0L),false);
        eq(recv.accepts(result,"received",4751L,1L),false);
        eq(recv.accepts(original,"received",4750L,1L),false);
        bad(()->new ReturnCommand(scope,UUID.randomUUID(),"request",original,10001,-1,""));
        bad(()->new ReturnCommand(scope,UUID.randomUUID(),"receive",original,-1,4750,"main"));
        bad(()->new ReturnCommand(scope,UUID.randomUUID(),"receive",original,1,4750,"bad/location"));
        bad(()->new ReturnCommand(scope,UUID.randomUUID(),"approve",original,1,4750,""));
        ReturnCommand approve=new ReturnCommand(scope,UUID.randomUUID(),"approve",result,-1,4750,"");
        eq(approve.body().size(),0);eq(approve.accepts(result,"approved",4750L,null),true);
        ReturnCommand reject=new ReturnCommand(scope,UUID.randomUUID(),"reject",result,-1,4750,"");
        eq(reject.accepts(result,"rejected",4750L,null),true);
        eq(ReturnCommand.definiteRejection(1,409,"return_quantity_exceeded"),true);
        eq(ReturnCommand.definiteRejection(2,409,"return_quantity_exceeded"),false);
        eq(ReturnCommand.definiteRejection(1,503,"return_quantity_exceeded"),false);
        eq(ReturnCommand.definiteRejection(1,409,"request_failed"),false);
        ReturnCommand.Pending first=new ReturnCommand.Pending(req,0);
        ReturnCommand.Pending second=ReturnCommand.Pending.decode(scope,first.nextAttempt().encode());
        eq(second.attempts,1);eq(second.command.key,req.key);eq(second.command.body(),req.body());
        eq(second.nextAttempt().command.key,req.key);
        QueueCipher cipher=new QueueCipher(new SecretKeySpec(new byte[32],"AES"));
        byte[] encrypted=cipher.seal(scope.company,scope.account,scope.origin,ReturnCommand.SLOT,second.encode());
        ReturnCommand.Pending restored=ReturnCommand.Pending.decode(scope,cipher.open(scope.company,scope.account,scope.origin,ReturnCommand.SLOT,encrypted));
        eq(restored.command.key,req.key);eq(restored.attempts,1);
        ReturnCommand.Scope other=new ReturnCommand.Scope("https://other.invalid",account,company);
        try{cipher.open(other.company,other.account,other.origin,ReturnCommand.SLOT,encrypted);throw new AssertionError("cross-origin decryption");}
        catch(java.security.GeneralSecurityException expected){}
        System.out.println("Return commands: immutable typed paths, ACK validation, scope-bound encrypted retry and rejection cases passed");
    }
}
