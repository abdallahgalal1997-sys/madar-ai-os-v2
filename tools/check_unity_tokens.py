"""Check palette and semantic contrast shared by web and Native Android."""
import json,re,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]
d=json.loads((root/'design/madar-unity-tokens.json').read_text())
css=(root/'web/experiences.css').read_text()
java=(root/'android/src/main/java/com/madar/field/MadarPalette.java').read_text()
app=(root/'web/app.js').read_text()
def lum(hexcode):
    rgb=[int(hexcode[n:n+2],16)/255 for n in (1,3,5)]
    return sum(w*(v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4) for w,v in zip((.2126,.7152,.0722),rgb))
def contrast(a,b):
    x,y=sorted((lum(a),lum(b)))
    return (y+.05)/(x+.05)
assert len(d['palettes'])==6
# Master DNA e7c5eaa is the owner-approved identity baseline.
canonical={'royal':'#142D50','titanium':'#454D59','emerald':'#145C46','amethyst':'#543779','burgundy':'#690D2A','pearl':'#929EAF'}
assert {p['id']:p['brand'] for p in d['palettes']}==canonical
for p in d['palettes']:
    assert p['id'] in app and p['id'] in java
    css_block=re.search(r'\[data-madar-palette='+p['id']+r'\]\s*\{([^}]+)\}',css)
    assert css_block,p['id']
    for k in ('brand','nav','accent','darkAccent','navRaised','navActive','lightCanvas','darkCanvas','darkSurface'):
        assert p[k].lower() in css_block[1].lower(),(p['id'],k,'web')
        assert p[k][1:].lower() in java.lower(),(p['id'],k,'native')
    assert re.search(r'\.madar-palette-choice\[data-palette='+p['id']+r'\] i\{background:'+p['brand']+r'\}',css),p['id']
    assert contrast('#FFFFFF',p['nav'])>=4.5,p['id']
    assert contrast(p['accent'],d['lightSurface'])>=4.5,p['id']
    assert contrast(p['darkAccent'],p['darkSurface'])>=4.5,p['id']
    assert contrast('#E8F0F9',p['navActive'])>=4.5,p['id']
assert 'madar-unity-route-reveal' in css and 'prefers-reduced-motion:reduce' in css
print('Unity: six Master DNA brand bases, shared palette values and measured text contrast verified on web/native.')
