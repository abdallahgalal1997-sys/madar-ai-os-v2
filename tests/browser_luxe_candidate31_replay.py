"""Read-only demo checks for the unified task center, all 3 roles."""
from playwright.sync_api import sync_playwright
from pathlib import Path
import os
h=Path(os.environ.get('LUXE_PREVIEW_HTML','/mnt/data/MADAR-LUXE-GLASS-INTERACTIVE-V31.html')).read_text()
with sync_playwright() as p:
 b=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox','--disable-dev-shm-usage'])
 for role,w in [('owner',1440),('rep',390),('accountant',390)]:
  page=b.new_page(viewport={'width':w,'height':900 if w>740 else 844},reduced_motion='reduce');page.set_default_timeout(7000);errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  page.set_content(h.replace("?location.hash.slice(1):'owner'","?location.hash.slice(1):'"+role+"'"));page.locator('.v2-page-title').wait_for(timeout=15000)
  page.locator('.luxe-search').click();page.locator('input[name=luxe_search]').fill('مركز المتابعات');page.locator('.luxe-command-results button').filter(has_text='مركز المتابعات').first.click();center=page.locator('.luxe-task-center');row=center.locator('[data-task-kind=collection]').first;row.wait_for();assert center.locator('[data-task-filter=approvals]').count()==(0 if role=='rep' else 1)
  center.locator('[data-task-filter=collection]').click();assert center.locator('[data-task-kind=visit]').count()==0
  row.get_by_role('button',name='تسجيل النتيجة').click();popup=page.locator('.luxe-operation-popup[open]');popup.wait_for();popup.locator('input[name=outcome]').fill('اختبار');popup.get_by_role('button',name='تسجيل النتيجة').click();popup.get_by_text('نسخة معاينة للقراءة فقط. شغّل السورس لتسجيل العمليات.',exact=True).wait_for();popup.get_by_role('button',name='إغلاق العملية').click();assert row.is_visible();assert not errors,errors;assert page.evaluate('document.documentElement.scrollWidth <= innerWidth+1');print('PASS read-only task center',role,flush=True);page.close()
 b.close()
