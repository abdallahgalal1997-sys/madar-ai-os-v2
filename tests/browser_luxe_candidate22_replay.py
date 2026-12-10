from playwright.sync_api import sync_playwright
from pathlib import Path
import json, re, os
out=Path(os.environ.get('LUXE_AUDIT_OUT','/tmp/luxe-candidate22'));out.mkdir(exist_ok=True)
html=Path(os.environ['LUXE_PREVIEW_HTML']).read_text()
records=[]
with sync_playwright() as p:
 b=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox','--disable-dev-shm-usage'])
 for role,w in [(r,w) for r in ('owner','accountant','rep') for w in (1440,390)]:
  page=b.new_page(viewport={'width':w,'height':900 if w==1440 else 844},reduced_motion='reduce');page.set_default_timeout(2500);errors=[];missing=[];page.on('pageerror',lambda e:errors.append(str(e)));page.on('console',lambda m:missing.append(m.text) if 'Offline demo: endpoint not captured' in m.text else None)
  page.set_content(html.replace("?location.hash.slice(1):'owner'","?location.hash.slice(1):'"+role+"'"));page.locator('.v2-page-title').wait_for(timeout=10000)
  ids=page.locator('.company-pages > div[id^=workspace-]').evaluate_all('(nodes)=>nodes.map(n=>n.id.slice(10))')
  # Explicit regression: no-result query then Escape and open again.
  try:
   page.locator('.luxe-search').click();page.locator('input[name=luxe_search]').fill('zz_no_result_zz');page.locator('.luxe-command-results .empty').wait_for();page.keyboard.press('Escape');assert not page.locator('dialog[aria-label="مركز البحث"]').evaluate('(e)=>e.open');page.locator('.luxe-search').click();page.keyboard.press('Escape');assert not page.locator('dialog[aria-label="مركز البحث"]').evaluate('(e)=>e.open');records.append(dict(role=role,width=w,kind='search_escape',id='search',status='PASS'))
  except Exception as e:records.append(dict(role=role,width=w,kind='search_escape',id='search',status='FAIL',detail=str(e)[:400]));page.evaluate("document.querySelector('.luxe-command')?.close()")
  for slug in ids:
   old=len(errors);oldm=len(missing)
   try:
    nav=page.locator(f'.luxe-sub-links button[aria-controls="workspace-{slug}"]');title=nav.locator('span').text_content().split(' (')[0]
    page.locator('.luxe-search').click();page.locator('input[name=luxe_search]').fill(title);btn=page.locator('.luxe-command-results button').filter(has_text=title).first;btn.click();active=page.locator('#workspace-'+slug);active.wait_for(state='visible');page.wait_for_timeout(90)
    assert page.locator('.company-pages > div[id^=workspace-]:not([hidden])').count()==1
    assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1')
    assert len(errors)==old,errors[old:]
    tabs=active.locator('.stock-tabs > button:visible');labels=tabs.all_text_contents();records.append(dict(role=role,width=w,kind='workspace',id=slug,status='PASS',tabs=labels,missing_fixture=missing[oldm:]))
    if role=='owner':page.screenshot(path=str(out/f'{slug}-{w}.png'))
    # Test direct search to each existing visible operational tab rather than manually opening the page first.
    for label in labels:
     old=len(errors);oldm=len(missing)
     try:
      page.locator('.luxe-search').click();page.locator('input[name=luxe_search]').fill(label.strip());rows=page.locator('.luxe-command-results button').filter(has_text=title+' · تبويب').filter(has_text=label.strip());assert rows.count()>0,'tab not found';rows.first.click();page.wait_for_timeout(70);assert active.locator('.stock-tabs > button[aria-pressed=true]:visible').filter(has_text=label.strip()).count()>0,'tab not selected';assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1');assert len(errors)==old,errors[old:];records.append(dict(role=role,width=w,kind='tab',id=slug+':'+label,status='PASS',missing_fixture=missing[oldm:]))
     except Exception as e:
      records.append(dict(role=role,width=w,kind='tab',id=slug+':'+label,status='FAIL',detail=str(e)[:500]));page.evaluate("document.querySelector('.luxe-command')?.close()")
   except Exception as e:
    records.append(dict(role=role,width=w,kind='workspace',id=slug,status='FAIL',detail=str(e)[:500]));page.evaluate("document.querySelector('.luxe-command')?.close()")
  print(role,w, 'total',sum(x['role']==role and x['width']==w for x in records),'fail',sum(x['role']==role and x['width']==w and x['status']=='FAIL' for x in records),flush=True)
  page.close();(out/'navigation-audit.json').write_text(json.dumps(records,ensure_ascii=False,indent=2))
 b.close()

assert records and all(r['status']=='PASS' for r in records), 'See navigation-audit.json for failed cases'
