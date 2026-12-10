from playwright.sync_api import sync_playwright
from pathlib import Path
import json,os
h=Path(os.environ.get('LUXE_PREVIEW_HTML','/mnt/data/MADAR-LUXE-GLASS-INTERACTIVE-V23.html')).read_text(); results=[]
with sync_playwright() as p:
 b=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox','--disable-dev-shm-usage'])
 for role,w in [('owner',1440),('owner',390),('accountant',390),('rep',390)]:
  page=b.new_page(viewport={'width':w,'height':900 if w>740 else 844},reduced_motion='reduce');page.set_default_timeout(6000); errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  page.set_content(h.replace("?location.hash.slice(1):'owner'","?location.hash.slice(1):'"+role+"'"));page.locator('.v2-page-title').wait_for(timeout=15000)
  if role!='rep':
   page.locator('.operational-executive .luxe-exec-metrics').wait_for();assert page.locator('.luxe-profit-metric .luxe-figure').inner_text()=='—';page.locator('.luxe-exec-metric').nth(1).click();page.locator('.bi-details').get_by_text('الحركات الأصلية · كل الحركات · تحصيل',exact=True).wait_for();assert page.locator('.bi-details .stock-responsive').count()>0
   page.locator('.luxe-search').click();page.locator('input[name=luxe_search]').fill('نظرة عامة');page.locator('.luxe-command-results button').filter(has_text='نظرة عامة').first.click();page.locator('.operational-stat').nth(2).click();assert page.locator('select[name=order_status]').input_value()=='active'
  else:page.locator('.luxe-day-focus').wait_for()
  assert not errors,errors;assert page.evaluate('document.documentElement.scrollWidth <= innerWidth + 1');results.append({'role':role,'width':w,'status':'PASS'});print('PASS REPLAY',role,w,flush=True);page.close()
 b.close()
Path(os.environ.get('LUXE_REPLAY_RESULTS','/tmp/luxe-v23-replay-tests.json')).write_text(json.dumps(results,indent=2))
