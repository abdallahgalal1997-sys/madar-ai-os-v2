"""C33 offline role profile and write protection."""
from playwright.sync_api import sync_playwright
from pathlib import Path
import os
h=Path(os.environ.get('LUXE_PREVIEW_HTML','/mnt/data/MADAR-LUXE-GLASS-INTERACTIVE-V33.html')).read_text()
with sync_playwright() as p:
 b=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox','--disable-dev-shm-usage'])
 for role,w in [('owner',1440),('rep',390),('accountant',390)]:
  page=b.new_page(viewport={'width':w,'height':900 if w>740 else 844},reduced_motion='reduce');page.set_default_timeout(8000);errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  page.set_content(h.replace("?location.hash.slice(1):'owner'","?location.hash.slice(1):'"+role+"'"));page.locator('.v2-page-title').wait_for(timeout=15000)
  page.locator('.luxe-search').click();page.locator('input[name=luxe_search]').fill('العملاء');page.locator('.luxe-command-results button').filter(has_text='العملاء').first.click();d=page.locator('.luxe-operational-directory');row=d.locator('.crm-customer-row').filter(has_text='صيدلية الأمل');row.locator('.crm-name').click();profile=page.locator('.luxe-customer360[open]');profile.locator('[data-profile-field=balance]').wait_for();assert profile.locator('.crm-tabs button').count()==4
  profile.locator('[data-view=statement]').click();assert profile.locator('.luxe-360-ledger-row').count()>0;profile.locator('[data-view=sales]').click();assert profile.locator('.luxe-360-documents').is_visible();profile.locator('[data-view=tasks]').click();profile.locator('[data-action="customer.collection"]').click();popup=page.locator('.luxe-operation-popup[open]');popup.wait_for();popup.locator('input[name=amount]').fill('1');popup.get_by_role('button',name='تسجيل تحصيل',exact=True).click();popup.get_by_text('نسخة معاينة للقراءة فقط. شغّل السورس لتسجيل العمليات.',exact=True).wait_for();popup.get_by_role('button',name='إغلاق العملية').click();assert profile.is_visible();assert not errors,errors;assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1');print('PASS profile replay tabs and readonly',role,flush=True);page.close()
 b.close()
