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
        require(NativeWorkspacePresentation.matches("أحمد مُحَمَّد","احمد محمد"));
        require(NativeWorkspacePresentation.matches("INV-0042"," inv-0042 "));
        require(!NativeWorkspacePresentation.matches("INV-0042","0043"));
        require(NativeWorkspacePresentation.matches("صنف",""));
        System.out.println("NativeWorkspacePresentationTest passed");
    }
}
