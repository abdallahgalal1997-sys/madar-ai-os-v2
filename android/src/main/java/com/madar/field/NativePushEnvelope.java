package com.madar.field;

import java.util.Map;
import java.util.UUID;

/** Opaque data-only message. No customer/order/financial details are accepted. */
final class NativePushEnvelope {
    final String company,device;
    final long revision,event;
    NativePushEnvelope(Map<String,String> data){
        if(data.size()!=4)throw new IllegalArgumentException("invalid_push_fields");
        company=BusinessIntent.canonical(data.get("company")).toString();
        device=BusinessIntent.canonical(data.get("device")).toString();
        revision=positive(data.get("revision"));event=positive(data.get("event_id"));
    }
    private static long positive(String value){
        if(value==null||!value.matches("[1-9][0-9]{0,18}"))throw new IllegalArgumentException("invalid_push_id");
        long n=Long.parseLong(value);if(n<=0)throw new IllegalArgumentException("invalid_push_id");return n;
    }
    String identity(){return company+":"+device+":"+revision+":"+event;}
    String scopedIdentity(String origin,String account){return UUID.nameUUIDFromBytes(("MADAR-business-origin-v1:"+origin).getBytes(java.nio.charset.StandardCharsets.UTF_8)).toString()+":"+account+":"+identity();}
}
