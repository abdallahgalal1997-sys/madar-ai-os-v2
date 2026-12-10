"""Read-only replay checks for C32 directory, all roles."""
from playwright.sync_api import sync_playwright
from pathlib import Path
import os
h=Path(os.environ.get('LUXE_PREVIEW_HTML','/mnt/data/MADAR-LUXE-GLASS-INTERACTIVE-V32.html')).read_text()
with sync_playwright() as p:
 b=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox','--disable-dev-shm-usage'])
 for role,w in [('owner',1440),('rep',390),('accountant',390)]:
  page=b.new_page(viewport={'width':w,'height':900 if w>740 else 844},reduced_motion='reduce');page.set_default_timeout(8000);errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  page.set_content(h.replace("?location.hash.slice(1):'owner'","?location.hash.slice(1):'"+role+"'"));page.locator('.v2-page-title').wait_for(timeout=15000)
  page.locator('.luxe-search').click();page.locator('input[name=luxe_search]').fill('العملاء');page.locator('.luxe-command-results button').filter(has_text='العملاء').first.click();d=page.locator('.luxe-operational-directory');rows=d.locator('.crm-customer-row');rows.first.wait_for();assert rows.count()==6
  d.locator('[data-directory-filter=visit]').click();page.wait_for_function("document.querySelectorAll('.luxe-operational-directory .crm-customer-row').length===1");d.locator('[data-directory-filter=all]').click();page.wait_for_function("document.querySelectorAll('.luxe-operational-directory .crm-customer-row').length===6")
  d.locator('input[name=search]').fill('صيدلية الأمل');page.wait_for_function("document.querySelectorAll('.luxe-operational-directory .crm-customer-row').length===1");row=rows.first;assert 'صيدلية الأمل' in row.inner_text();row.locator('.luxe-directory-more summary').click();row.locator('[data-action="customer.collection"]').click();popup=page.locator('.luxe-operation-popup[open]');popup.wait_for();popup.locator('input[name=amount]').fill('1');popup.get_by_role('button',name='تسجيل تحصيل',exact=True).click();popup.get_by_text('نسخة معاينة للقراءة فقط. شغّل السورس لتسجيل العمليات.',exact=True).wait_for();popup.get_by_role('button',name='إغلاق العملية').click();assert not errors,errors;assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1');print('PASS directory replay filters and readonly',role,flush=True);page.close()
 b.close()
