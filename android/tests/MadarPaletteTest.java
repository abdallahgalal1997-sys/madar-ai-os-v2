package com.madar.field;
public final class MadarPaletteTest {
    public static void main(String[] args){
        if(MadarPalette.values().length!=6)throw new AssertionError("palette count");
        if(MadarPalette.select("unknown")!=MadarPalette.ROYAL||MadarPalette.select(null)!=MadarPalette.ROYAL)throw new AssertionError("safe fallback");
        int[] brand={0xFF142D50,0xFF454D59,0xFF145C46,0xFF543779,0xFF690D2A,0xFF929EAF};
        for(MadarPalette p:MadarPalette.values()){
            if(p.brand!=brand[p.ordinal()])throw new AssertionError("Master DNA brand: "+p.id);
            if(MadarPalette.select(p.id)!=p||p.canvas(true)==p.canvas(false)||p.focus(true)==p.focus(false)||p.ink(true)==p.ink(false))throw new AssertionError(p.id);
        }
        System.out.println("MadarPaletteTest passed");
    }
}
