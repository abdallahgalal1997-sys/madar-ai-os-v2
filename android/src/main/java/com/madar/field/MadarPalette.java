package com.madar.field;

/** Generated palette values from design/madar-unity-tokens.json. No Android or domain dependency. */
public enum MadarPalette {
    ROYAL("royal", "كحلي ملكي", 0xFF142D50, 0xFF142D50, 0xFFA4C9FF, 0xFF243C5C, 0xFF304665, 0xFFF2F5F9, 0xFF111925, 0xFF202B3A, 0xFF142D50),
    TITANIUM("titanium", "تيتانيوم", 0xFF454D59, 0xFF454D59, 0xFFBBCEDB, 0xFF525965, 0xFF5B626D, 0xFFF3F5F6, 0xFF1A2025, 0xFF2B343D, 0xFF454D59),
    EMERALD("emerald", "زمردي", 0xFF145C46, 0xFF145C46, 0xFF8FDEC5, 0xFF246753, 0xFF30705C, 0xFFEDF6F2, 0xFF14251F, 0xFF233A31, 0xFF145C46),
    AMETHYST("amethyst", "بنفسجي", 0xFF543779, 0xFF543779, 0xFFD8C1FA, 0xFF604582, 0xFF694F89, 0xFFF5F1FA, 0xFF211A2C, 0xFF332641, 0xFF543779),
    BURGUNDY("burgundy", "خمري", 0xFF690D2A, 0xFF690D2A, 0xFFF0ADC1, 0xFF741E39, 0xFF7B2A44, 0xFFFAF2EF, 0xFF281B20, 0xFF422C35, 0xFF690D2A),
    PEARL("pearl", "لؤلؤي", 0xFF36465A, 0xFF52647A, 0xFFBBD4F2, 0xFF445366, 0xFF4E5C6E, 0xFFF4F6F8, 0xFF202A35, 0xFF303F50, 0xFF929EAF);
    public final String id,label;
    public final int nav,accent,darkAccent,navRaised,navActive,lightCanvas,darkCanvas,darkSurface,brand;
    MadarPalette(String id,String label,int nav,int accent,int darkAccent,int navRaised,int navActive,int lightCanvas,int darkCanvas,int darkSurface,int brand){
        this.id=id;this.label=label;this.nav=nav;this.accent=accent;this.darkAccent=darkAccent;this.navRaised=navRaised;this.navActive=navActive;this.lightCanvas=lightCanvas;this.darkCanvas=darkCanvas;this.darkSurface=darkSurface;this.brand=brand;
    }
    public static MadarPalette select(String id){for(MadarPalette p:values())if(p.id.equals(id))return p;return ROYAL;}
    public int canvas(boolean dark){return dark?darkCanvas:lightCanvas;}
    public int surface(boolean dark){return dark?darkSurface:0xFFFFFFFF;}
    public int ink(boolean dark){return dark?0xFFF1F5FB:0xFF142B3E;}
    public int focus(boolean dark){return dark?darkAccent:accent;}
}
