package com.madar.field;

/** Generated palette values from design/madar-unity-tokens.json. No Android or domain dependency. */
public enum MadarPalette {
    ROYAL("royal", "كحلي ملكي", 0xFF10273D, 0xFF215FA9, 0xFFA4C9FF, 0xFF203E59, 0xFF2B5279, 0xFFF2F5F9, 0xFF111925, 0xFF202B3A),
    TITANIUM("titanium", "تيتانيوم", 0xFF263039, 0xFF475D6C, 0xFFBBCEDB, 0xFF394B58, 0xFF4B6170, 0xFFF3F5F6, 0xFF1A2025, 0xFF2B343D),
    EMERALD("emerald", "زمردي", 0xFF103B35, 0xFF176E5A, 0xFF8FDEC5, 0xFF215449, 0xFF286B59, 0xFFEDF6F2, 0xFF14251F, 0xFF233A31),
    AMETHYST("amethyst", "بنفسجي", 0xFF302640, 0xFF684592, 0xFFD8C1FA, 0xFF47365D, 0xFF604981, 0xFFF5F1FA, 0xFF211A2C, 0xFF332641),
    BURGUNDY("burgundy", "خمري", 0xFF48242E, 0xFF873C50, 0xFFF0ADC1, 0xFF603442, 0xFF794653, 0xFFFAF2EF, 0xFF281B20, 0xFF422C35),
    PEARL("pearl", "لؤلؤي", 0xFF27394B, 0xFF42658A, 0xFFBBD4F2, 0xFF3A4F65, 0xFF4A6682, 0xFFF4F6F8, 0xFF202A35, 0xFF303F50);
    public final String id,label;
    public final int nav,accent,darkAccent,navRaised,navActive,lightCanvas,darkCanvas,darkSurface;
    MadarPalette(String id,String label,int nav,int accent,int darkAccent,int navRaised,int navActive,int lightCanvas,int darkCanvas,int darkSurface){
        this.id=id;this.label=label;this.nav=nav;this.accent=accent;this.darkAccent=darkAccent;this.navRaised=navRaised;this.navActive=navActive;this.lightCanvas=lightCanvas;this.darkCanvas=darkCanvas;this.darkSurface=darkSurface;
    }
    public static MadarPalette select(String id){for(MadarPalette p:values())if(p.id.equals(id))return p;return ROYAL;}
    public int canvas(boolean dark){return dark?darkCanvas:lightCanvas;}
    public int surface(boolean dark){return dark?darkSurface:0xFFFFFFFF;}
    public int ink(boolean dark){return dark?0xFFF1F5FB:0xFF142B3E;}
    public int focus(boolean dark){return dark?darkAccent:accent;}
}
