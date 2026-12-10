"""C33: preserve the role-scoped V32 replay data and transport; refresh only UI assets."""
from pathlib import Path
import re,sys,json
root=Path(__file__).resolve().parents[1];source=Path(sys.argv[1]).read_text();out=Path(sys.argv[2]);data=json.loads(re.search(r'<script id="demo-data" type="application/json">(.*?)</script>',source,re.S)[1]);date=data['date']
css=(root/'web/style.css').read_text();prior=re.search(r'<style>(.*?)</style>',source,re.S)[1];toolbar=prior[prior.index('#demo-toolbar{'):];source=re.sub(r'<style>.*?</style>',lambda _: '<style>'+css+'\n'+toolbar+'</style>',source,count=1,flags=re.S)
js=(root/'web/app.js').read_text().replace("new URLSearchParams(location.search).get('ui') === 'luxe'",'true',1).replace('cairoDate.format(new Date())',json.dumps(date)).replace('const errors = {',"const errors = {\n  demo_readonly:'نسخة معاينة للقراءة فقط. شغّل السورس لتسجيل العمليات.',\n  demo_missing:'هذا المسار غير متاح في بيانات المعاينة المحفوظة. شغّل السورس للتجربة الكاملة.',",1)
match=list(re.finditer(r'<script>(.*?)</script>',source,re.S))[-1];source=source[:match.start(1)]+js.replace('</script','<\\/script')+source[match.end(1):];out.write_text(source)
