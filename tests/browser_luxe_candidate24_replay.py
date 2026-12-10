"""Test offline replay without mutations, using the same C24 frontend assets."""
from playwright.sync_api import sync_playwright
from pathlib import Path
import os
h=Path(os.environ.get('LUXE_PREVIEW_HTML','/mnt/data/MADAR-LUXE-GLASS-INTERACTIVE-V24.html')).read_text()
with sync_playwright() as p:
 b=p.chromium.launch(executable_path='/usr/bin/chromium',args=['--no-sandbox','--disable-dev-shm-usage'])
 for role,w in [('owner',1440),('rep',390),('accountant',390)]:
  page=b.new_page(viewport={'width':w,'height':900 if w>740 else 844},reduced_motion='reduce');page.set_default_timeout(6000);errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
  page.set_content(h.replace("?location.hash.slice(1):'owner'","?location.hash.slice(1):'"+role+"'"));page.locator('.v2-page-title').wait_for(timeout=15000)
  page.get_by_role('button',name='مركز الإجراءات',exact=True).click();page.locator('.luxe-action-results [data-action="customer.order"]').click();popup=page.locator('.luxe-operation-popup[open]');popup.wait_for();popup.locator('.sale-product button:not([disabled])').first.click();popup.get_by_role('button',name='مراجعة وحفظ').click();review=page.locator('.sale-review[open]');review.wait_for();review.get_by_role('button',name='تأكيد الحفظ').click();review.get_by_text('نسخة معاينة للقراءة فقط. شغّل السورس لتسجيل العمليات.',exact=True).wait_for();assert review.is_visible();review.get_by_role('button',name='رجوع').click();popup.get_by_role('button',name='إغلاق العملية').click();popup.wait_for(state='hidden');assert not errors,errors;print('PASS readonly popup replay',role,w,flush=True);page.close()
 b.close()
