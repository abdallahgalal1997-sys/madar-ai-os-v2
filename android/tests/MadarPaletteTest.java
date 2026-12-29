package com.madar.field;
public final class MadarPaletteTest {
    public static void main(String[] args){
        if(MadarPalette.values().length!=6)throw new AssertionError("palette count");
        if(MadarPalette.select("unknown")!=MadarPalette.ROYAL||MadarPalette.select(null)!=MadarPalette.ROYAL)throw new AssertionError("safe fallback");
        for(MadarPalette p:MadarPalette.values()){
            if(MadarPalette.select(p.id)!=p||p.canvas(true)==p.canvas(false)||p.focus(true)==p.focus(false)||p.ink(true)==p.ink(false))throw new AssertionError(p.id);
        }
        System.out.println("MadarPaletteTest passed");
    }
}
