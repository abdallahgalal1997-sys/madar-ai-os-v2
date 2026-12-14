package com.madar.field;
import java.util.UUID;
import java.util.Arrays;
import javax.crypto.KeyGenerator;
import java.nio.charset.StandardCharsets;
import java.security.GeneralSecurityException;

public final class BusinessIntentTest {
    static void check(boolean condition){if(!condition)throw new AssertionError();}
    public static void main(String[] args)throws Exception {
        String account=UUID.randomUUID().toString(),company=UUID.randomUUID().toString(),op=UUID.randomUUID().toString(),result=UUID.randomUUID().toString();
        String origin="https://madar.example.test";
        BusinessIntent intent=new BusinessIntent(origin,account,company,op,"collection");
        check(intent.accepts("accepted",op,account,company,"collection",result));
        check(!intent.accepts("pending",op,account,company,"collection",result));
        check(!intent.accepts("accepted",UUID.randomUUID().toString(),account,company,"collection",result));
        check(!intent.accepts("accepted",op,UUID.randomUUID().toString(),company,"collection",result));
        check(!intent.accepts("accepted",op,account,UUID.randomUUID().toString(),"collection",result));
        check(!intent.accepts("accepted",op,account,company,"order",result));
        check(!intent.accepts("accepted",op,account,company,"collection","not-an-id"));
        check(BusinessIntent.disposition(401).equals("AUTH"));
        for(int status:new int[]{400,403,404,409})check(BusinessIntent.disposition(status).equals("REVIEW"));
        for(int status:new int[]{0,408,425,429,500,503})check(BusinessIntent.disposition(status).equals("PENDING"));
        KeyGenerator gen=KeyGenerator.getInstance("AES");gen.init(256);
        QueueCipher cipher=new QueueCipher(gen.generateKey());
        byte[] content="{\"amount\":1775}".getBytes(StandardCharsets.UTF_8);
        byte[] cipherText=cipher.seal(intent.company,intent.account,intent.origin,intent.operation,content);
        check(Arrays.equals(content,cipher.open(intent.company,intent.account,intent.origin,intent.operation,cipherText)));
        for(BusinessIntent other:new BusinessIntent[]{
                new BusinessIntent("https://other.example.test",account,company,op,"collection"),
                new BusinessIntent(origin,UUID.randomUUID().toString(),company,op,"collection"),
                new BusinessIntent(origin,account,UUID.randomUUID().toString(),op,"collection"),
                new BusinessIntent(origin,account,company,UUID.randomUUID().toString(),"collection")}){
            try{cipher.open(other.company,other.account,other.origin,other.operation,cipherText);throw new AssertionError("cross-scope decrypt");}
            catch(GeneralSecurityException expected){}
        }
        System.out.println("BusinessIntentTest: ACK identity, HTTP disposition and encrypted scope passed");
    }
}
