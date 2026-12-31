package com.madar.field;

import java.util.Arrays;

public final class NativeWorkspacePresentationTest {
    private static void require(boolean ok){if(!ok)throw new AssertionError();}
    public static void main(String[] args){
        require(Arrays.equals(NativeWorkspacePresentation.sections("owner"),new String[]{"home","sales","finance","stock","more"}));
        require(Arrays.equals(NativeWorkspacePresentation.sections("accountant"),new String[]{"home","finance","sales","more"}));
        for(String role:new String[]{"rep","store","platform",""}){
            try{NativeWorkspacePresentation.sections(role);throw new AssertionError("unauthorized navigation");}
            catch(IllegalArgumentException expected){}
        }
        String company="11111111-2222-3333-4444-555555555555";
        require(NativeWorkspacePresentation.singleFieldHome(true,1,"rep","account",company,""));
        require(NativeWorkspacePresentation.singleFieldHome(true,1,"rep","account",company,company));
        require(!NativeWorkspacePresentation.singleFieldHome(false,1,"rep","account",company,""));
        require(!NativeWorkspacePresentation.singleFieldHome(true,2,"rep","account",company,""));
        require(!NativeWorkspacePresentation.singleFieldHome(true,1,"owner","account",company,""));
        require(!NativeWorkspacePresentation.singleFieldHome(true,1,"rep","",company,""));
        require(!NativeWorkspacePresentation.singleFieldHome(true,1,"rep","account","bad",""));
        require(!NativeWorkspacePresentation.singleFieldHome(true,1,"rep","account",company,"other"));
        require(Arrays.equals(NativeWorkspacePresentation.fieldLabels(),new String[]{"يومي","عملائي","عمليات","عهدتي","المزيد"}));
        require(Arrays.equals(NativeWorkspacePresentation.fieldSections(),new String[]{"home","customers","sales","stock","more"}));
        require("customers".equals(NativeWorkspacePresentation.fieldDestination(1)));
        require("stock".equals(NativeWorkspacePresentation.fieldDestination(3)));
        try{NativeWorkspacePresentation.fieldDestination(5);throw new AssertionError("invalid destination");}catch(IllegalArgumentException expected){}
        require(NativeWorkspacePresentation.matches("أحمد مُحَمَّد","احمد محمد"));
        require(NativeWorkspacePresentation.matches("INV-0042"," inv-0042 "));
        require(!NativeWorkspacePresentation.matches("INV-0042","0043"));
        require(NativeWorkspacePresentation.matches("صنف",""));
        System.out.println("NativeWorkspacePresentationTest passed");
    }
}
