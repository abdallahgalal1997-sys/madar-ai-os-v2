package com.madar.field;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;

/** Immutable, typed online command; never invents the server's financial result. */
final class ReturnCommand {
    static final UUID SLOT=UUID.nameUUIDFromBytes("MADAR-return-pending-v1".getBytes(StandardCharsets.UTF_8));
    static final class Scope {
        final UUID company,account,origin;
        Scope(String server,String account,String company){
            if(server==null||!server.startsWith("https://")||server.length()>2048)throw new IllegalArgumentException("invalid_origin");
            this.origin=UUID.nameUUIDFromBytes(("MADAR-return-origin-v1:"+server).getBytes(StandardCharsets.UTF_8));
            this.account=BusinessIntent.canonical(account);this.company=BusinessIntent.canonical(company);
        }
        String slot(){return origin+":"+account+":"+company;}
        boolean same(Scope other){return other!=null&&slot().equals(other.slot());}
    }
    final Scope scope;final UUID key;final String kind,ref,destination;final long qty,expectedAmount;
    ReturnCommand(Scope scope,UUID key,String kind,String ref,long qty,long expectedAmount,String destination){
        this.scope=Objects.requireNonNull(scope);this.key=Objects.requireNonNull(key);
        this.kind=Objects.requireNonNull(kind);this.ref=BusinessIntent.canonical(ref).toString();
        this.destination=Objects.requireNonNull(destination);this.qty=qty;this.expectedAmount=expectedAmount;
        switch(kind){
            case "request": if(qty<1||qty>10000||expectedAmount!=-1||!destination.isEmpty())throw invalid();break;
            case "receive":
                if(qty<0||expectedAmount<0)throw invalid();
                if(!destination.isEmpty()&&!"main".equals(destination))BusinessIntent.canonical(destination);
                break;
            case "approve":case "reject":
                if(qty!=-1||expectedAmount<0||!destination.isEmpty())throw invalid();break;
            default:throw invalid();
        }
    }
    private static IllegalArgumentException invalid(){return new IllegalArgumentException("invalid_return_command");}
    String path(){return "/companies/"+scope.company+("request".equals(kind)?"/orders/"+ref+"/returns":"/returns/"+ref+"/"+kind);}
    Map<String,Object> body(){
        Map<String,Object> data=new LinkedHashMap<>();
        if("request".equals(kind))data.put("qty",qty);
        if("receive".equals(kind)){data.put("sellable_qty",qty);if(!destination.isEmpty())data.put("stock_destination",destination);}
        return Collections.unmodifiableMap(data);
    }
    boolean allowed(String role,boolean canRequest,boolean canReview){
        return "request".equals(kind)?ReturnWorkspace.supports(role)&&canRequest:
                ("owner".equals(role)||"accountant".equals(role))&&canReview;
    }
    boolean accepts(String id,String status,long amount,Long sellable){
        try{BusinessIntent.canonical(id);}catch(RuntimeException e){return false;}
        if(amount<0)return false;
        if("request".equals(kind))return "pending".equals(status)&&sellable==null;
        String target="approve".equals(kind)?"approved":"reject".equals(kind)?"rejected":"received";
        return ref.equals(id)&&target.equals(status)&&amount==expectedAmount&&
                ("receive".equals(kind)?sellable!=null&&sellable==qty:sellable==null);
    }
    static boolean definiteRejection(int attempts,int status,String code){
        if(attempts!=1||code==null)return false;
        if(status==400)return Arrays.asList("invalid_return_fields","invalid_sellable_qty").contains(code);
        if(status==409)return Arrays.asList("return_quantity_exceeded","return_requires_invoice","invalid_return_stage","postgres_write_scope","posting_period_closed").contains(code);
        if(status==404)return Arrays.asList("stock_location_not_found","order_not_found","return_not_found").contains(code);
        return false;
    }
    static final class Pending {
        final ReturnCommand command;final int attempts;
        Pending(ReturnCommand command,int attempts){if(attempts<0)throw invalid();this.command=Objects.requireNonNull(command);this.attempts=attempts;}
        Pending nextAttempt(){if(attempts==Integer.MAX_VALUE)throw invalid();return new Pending(command,attempts+1);}
        byte[] encode()throws IOException{
            ByteArrayOutputStream raw=new ByteArrayOutputStream();
            try(DataOutputStream out=new DataOutputStream(raw)){
                out.writeInt(1);out.writeUTF(command.scope.slot());out.writeUTF(command.key.toString());
                out.writeUTF(command.kind);out.writeUTF(command.ref);out.writeLong(command.qty);
                out.writeLong(command.expectedAmount);out.writeUTF(command.destination);out.writeInt(attempts);
            }return raw.toByteArray();
        }
        static Pending decode(Scope scope,byte[] bytes)throws IOException{
            if(bytes.length>4096)throw invalid();
            try(DataInputStream in=new DataInputStream(new ByteArrayInputStream(bytes))){
                if(in.readInt()!=1||!scope.slot().equals(in.readUTF()))throw invalid();
                ReturnCommand command=new ReturnCommand(scope,BusinessIntent.canonical(in.readUTF()),in.readUTF(),in.readUTF(),in.readLong(),in.readLong(),in.readUTF());
                Pending pending=new Pending(command,in.readInt());if(in.read()!=-1)throw invalid();return pending;
            }
        }
    }
}
