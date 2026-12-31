package com.madar.field;

import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;

/** Scoped immutable custody command; the server owns all posting and balances. */
final class CustodyCommand {
    static final UUID SLOT=UUID.nameUUIDFromBytes("MADAR-custody-pending-v1".getBytes(StandardCharsets.UTF_8));
    final ReturnCommand.Scope scope;
    final UUID key;
    final String kind,ref,rep,product,note;
    final long qty;
    CustodyCommand(ReturnCommand.Scope scope,UUID key,String kind,String ref,String rep,String product,long qty,String note){
        this.scope=Objects.requireNonNull(scope);this.key=Objects.requireNonNull(key);
        this.kind=kind;this.ref=ref;this.rep=rep;this.product=product;this.qty=qty;this.note=note;
        switch(kind){
            case "stock_issue":case "stock_return":
                BusinessIntent.canonical(rep);BusinessIntent.canonical(product);
                if(!ref.isEmpty()||qty<1||qty>10000||!note.isEmpty())throw invalid();break;
            case "stock_receive":case "stock_recover":
                BusinessIntent.canonical(ref);
                if(!rep.isEmpty()||!product.isEmpty()||qty<1||qty>10000||note.length()>250||
                    ("stock_recover".equals(kind)?note.trim().isEmpty():!note.isEmpty()))throw invalid();break;
            case "cash_request":
                if(!ref.isEmpty()||!rep.isEmpty()||!product.isEmpty()||qty<1||qty>10000000000000L||!note.isEmpty())throw invalid();break;
            case "stock_approve":case "stock_reject":case "cash_approve":case "cash_reject":
                BusinessIntent.canonical(ref);
                if(!rep.isEmpty()||!product.isEmpty()||qty!=-1||!note.isEmpty())throw invalid();break;
            default:throw invalid();
        }
    }
    private static IllegalArgumentException invalid(){return new IllegalArgumentException("invalid_custody_command");}
    boolean allowed(String role,Set<String> actions){
        if(!actions.contains(kind))return false;
        if("rep".equals(role))return (kind.equals("stock_return")&&rep.equals(scope.account.toString()))||kind.equals("stock_receive")||kind.equals("cash_request");
        return ("owner".equals(role)||"accountant".equals(role))&&!Arrays.asList("stock_receive","cash_request").contains(kind);
    }
    String path(){
        String root="/companies/"+scope.company;
        if(kind.equals("stock_issue")||kind.equals("stock_return"))return root+"/stock-transfers";
        if(kind.equals("cash_request"))return root+"/handovers";
        return root+(kind.startsWith("stock_")?"/stock-transfers/":"/handovers/")+ref+"/"+kind.substring(kind.indexOf('_')+1);
    }
    Map<String,Object> body(){
        Map<String,Object> b=new LinkedHashMap<>();
        if(kind.equals("stock_issue")||kind.equals("stock_return")){b.put("rep",rep);b.put("product",product);b.put("direction",kind.substring(6));b.put("qty",qty);}
        else if(kind.equals("stock_receive")||kind.equals("stock_recover")){b.put("qty",qty);if(!note.isEmpty())b.put("note",note);}
        else if(kind.equals("cash_request"))b.put("amount",qty);
        return Collections.unmodifiableMap(b);
    }
    boolean accepts(String id,String status,Long received,Long recovered,Long remaining){
        try{BusinessIntent.canonical(id);}catch(RuntimeException e){return false;}
        if(!ref.isEmpty()&&!ref.equals(id))return false;
        switch(kind){
            case "stock_issue":return Arrays.asList("pending","in_transit").contains(status);
            case "stock_return":return Arrays.asList("pending","posted").contains(status);
            case "stock_approve":return Arrays.asList("posted","in_transit").contains(status);
            case "stock_reject":case "cash_reject":return "rejected".equals(status);
            case "cash_request":return "pending".equals(status);
            case "cash_approve":return "approved".equals(status);
            case "stock_receive":case "stock_recover":
                return received!=null&&recovered!=null&&remaining!=null&&received>=0&&recovered>=0&&remaining>=0&&
                    (kind.equals("stock_receive")?received>=qty:recovered>=qty)&&
                    (remaining>0?"partial".equals(status):Arrays.asList("posted","closed").contains(status));
            default:return false;
        }
    }
    static boolean definiteRejection(int attempts,int status,String code){
        if(attempts!=1||code==null)return false;
        if(status==400)return Arrays.asList("invalid_stock_transfer","invalid_stock_dispatch_note","invalid_handover_fields").contains(code);
        if(status==409)return Arrays.asList("stock_short","stock_transfer_reviewed","stock_dispatch_quantity_exceeded","stock_dispatch_closed","insufficient_custody","handover_reviewed","posting_period_closed").contains(code);
        if(status==404)return Arrays.asList("stock_location_not_found","product_not_found","stock_transfer_not_found","stock_dispatch_not_found","handover_not_found").contains(code);
        return false;
    }
    static final class Pending {
        final CustodyCommand command;final int attempts;
        Pending(CustodyCommand command,int attempts){if(attempts<0)throw invalid();this.command=Objects.requireNonNull(command);this.attempts=attempts;}
        Pending nextAttempt(){return new Pending(command,Math.addExact(attempts,1));}
        byte[] encode()throws IOException{
            ByteArrayOutputStream raw=new ByteArrayOutputStream();
            try(DataOutputStream out=new DataOutputStream(raw)){
                out.writeInt(1);out.writeUTF(command.scope.slot());out.writeUTF(command.key.toString());
                out.writeUTF(command.kind);out.writeUTF(command.ref);out.writeUTF(command.rep);out.writeUTF(command.product);out.writeLong(command.qty);
                out.writeUTF(command.note);out.writeInt(attempts);
            }return raw.toByteArray();
        }
        static Pending decode(ReturnCommand.Scope scope,byte[] bytes)throws IOException{
            if(bytes.length>4096)throw invalid();
            try(DataInputStream in=new DataInputStream(new ByteArrayInputStream(bytes))){
                if(in.readInt()!=1||!scope.slot().equals(in.readUTF()))throw invalid();
                CustodyCommand cmd=new CustodyCommand(scope,BusinessIntent.canonical(in.readUTF()),in.readUTF(),in.readUTF(),in.readUTF(),in.readUTF(),in.readLong(),in.readUTF());
                Pending p=new Pending(cmd,in.readInt());if(in.read()!=-1)throw invalid();return p;
            }
        }
    }
}
