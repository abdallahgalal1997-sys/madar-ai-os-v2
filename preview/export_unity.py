"""Export only the private visual gate. No API script, sessions or storage from production."""
from pathlib import Path
import json, re, shutil, sys
base=Path(__file__).resolve().parents[1]
web=base/'web'
src=web/'unity'
out=Path(sys.argv[1]).resolve()
if out.exists() and any(out.iterdir()):
    raise ValueError('Use an empty output directory')
out.mkdir(exist_ok=True,parents=True)
shell=(web/'index.html').read_text()
html=shell[:shell.index('  <title>')]+'''  <title>MADAR OS | مدار</title>
  <meta name="robots" content="noindex,nofollow">
  <meta http-equiv="Content-Security-Policy" content="default-src 'self'; connect-src 'none'; object-src 'none'; base-uri 'none'; form-action 'none'; style-src 'self' 'unsafe-inline'">
  <link rel="stylesheet" href="unity.css">
  <script defer src="contracts.js"></script>
  <script defer src="sample.js"></script>
  <script defer src="workspace.js"></script>
</head>
<body>
  <main id="workspace"></main>
  <dialog aria-labelledby="dialogTitle"></dialog>
  <div role="status" id="notice"></div>
</body></html>'''
(out/'index.html').write_text(html)
app=(web/'app.js').read_text()
tokens=json.loads((base/'design/madar-unity-tokens.json').read_text())
assert len(tokens['palettes'])==6
shared=[re.search(r'^const cairoDate = .*?;$',app,re.M)[0]]
for name in ['luxeInvoiceDay','madarDailyAccount','madarArabicAmount']:
    shared.append(re.search(r'^function '+name+r'\([^\n]+\{.*?^\}',app,re.M|re.S)[0])
(out/'contracts.js').write_text('const unityTokens='+json.dumps(tokens)+';\n'+'\n'.join(shared))
for asset in ('unity.css','sample.js','workspace.js'):
    shutil.copyfile(src/asset,out/asset)
shutil.copyfile(web/'madar-identity.webp',out/'madar-identity.webp')
for weight in ('Regular','Bold'):
    shutil.copyfile("/usr/share/fonts/truetype/noto/NotoSansArabic-"+weight+".ttf",out/(weight+".ttf"))
shutil.copyfile('/usr/share/doc/fonts-noto-core/copyright',out/'Noto-LICENSE.txt')
