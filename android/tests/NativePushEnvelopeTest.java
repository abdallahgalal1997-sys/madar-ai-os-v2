package com.madar.field;
import java.util.Map;
import java.util.HashMap;
import java.util.UUID;

public final class NativePushEnvelopeTest {
    static void check(boolean ok){if(!ok)throw new AssertionError();}
    public static void main(String[] args){
        String company=UUID.randomUUID().toString(),device=UUID.randomUUID().toString(),actor=UUID.randomUUID().toString();
        Map<String,String> data=Map.of("company",company,"device",device,"revision","1","event_id","42");
        NativePushEnvelope a=new NativePushEnvelope(data),b=new NativePushEnvelope(data);
        check(a.identity().equals(b.identity()));check(a.event==42&&a.revision==1);
        check(!a.scopedIdentity("https://a.example",actor).equals(b.scopedIdentity("https://b.example",actor)));
        check(!a.scopedIdentity("https://a.example",actor).equals(b.scopedIdentity("https://a.example",UUID.randomUUID().toString())));
        for(Map<String,String> malformed:java.util.List.of(Map.of("company",company,"device",device,"revision","0","event_id","42"),Map.of("company",company,"device",device,"revision","1","event_id","42","customer","private"),Map.of("company",company,"device","not-a-device","revision","1","event_id","42"))){
            try{new NativePushEnvelope(malformed);throw new AssertionError("accepted malformed");}catch(IllegalArgumentException expected){}
        }
        System.out.println("NativePushEnvelopeTest: strict opaque payload, account and origin dedup scope passed");
    }
}
