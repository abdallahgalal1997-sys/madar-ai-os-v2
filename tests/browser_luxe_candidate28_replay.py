"""Offline replay opens the real nested operation shell and cannot mutate data."""
from playwright.sync_api import sync_playwright
from pathlib import Path
import os
h=Path(os.environ.get('LUXE_PREVIEW_HTML','/mnt/data/MADAR-LUXE-GLASS-INTERACTIVE-V28.html')).read_text()
with sync_playwright() as p:
 b=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox','--disable-dev-shm-usage'])
 for role,w in [('owner',1440),('rep',390),('accountant',390)]:
  page=b.new_page(viewport={'width':w,'height':900 if w>740 else 844},reduced_motion='reduce');page.set_default_timeout(7000);errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  page.set_content(h.replace("?location.hash.slice(1):'owner'","?location.hash.slice(1):'"+role+"'"));page.locator('.v2-page-title').wait_for(timeout=15000)
  if role=='rep':
   page.locator('.luxe-search').click();page.locator('input[name=luxe_search]').fill('يومي');page.locator('.luxe-command-results button').filter(has_text='يومي').first.click();page.locator('.luxe-day-start').click();visit=page.locator('.luxe-visit-dialog[open]');visit.wait_for();visit.locator('.luxe-visit-actions [data-action="customer.collection"]').click();popup=page.locator('.luxe-operation-popup[open]');popup.wait_for();assert popup.locator('select[name=customer]').evaluate('e=>!!e.closest("[inert]")');popup.locator('input[name=amount]').fill('3.21');popup.get_by_role('button',name='تسجيل تحصيل',exact=True).click();popup.get_by_text('نسخة معاينة للقراءة فقط. شغّل السورس لتسجيل العمليات.',exact=True).wait_for();popup.get_by_role('button',name='إغلاق العملية').click();assert visit.is_visible();assert 'لم يتم حفظ إجراءات' in visit.locator('.luxe-visit-operations').inner_text();visit.locator('.luxe-visit-back').click();print('PASS readonly visit operations and return',role,w,flush=True)
  else:
   page.get_by_role('button',name='مركز الإجراءات',exact=True).click();page.locator('.luxe-action-results [data-action="customer.order"]').click();popup=page.locator('.luxe-operation-popup[open]');popup.wait_for();popup.locator('.sale-product button:not([disabled])').first.click();popup.get_by_role('button',name='مراجعة وحفظ').click();review=page.locator('.sale-review[open]');review.wait_for();review.get_by_role('button',name='تأكيد الحفظ').click();review.get_by_text('نسخة معاينة للقراءة فقط. شغّل السورس لتسجيل العمليات.',exact=True).wait_for();review.get_by_role('button',name='رجوع').click();popup.get_by_role('button',name='إغلاق العملية').click();print('PASS readonly sale',role,w,flush=True)
  assert not errors,errors;page.close()
 b.close()
