"""Rendered UI fixture tests; no PostgreSQL or real checkout claims."""
import os,re,unittest
from pathlib import Path

@unittest.skipUnless(os.environ.get('MADAR_BROWSER_TEST')=='1','opt-in browser test')
class BlancaBrowser(unittest.TestCase):
    def setUp(self):
        from playwright.sync_api import sync_playwright
        self.p=sync_playwright().start();self.addCleanup(self.p.stop)
        self.browser=self.p.chromium.launch(executable_path=os.environ.get('CHROMIUM_PATH','/usr/bin/chromium'),args=['--no-sandbox']);self.addCleanup(self.browser.close)
    def page(self,mode,width,available=True,malicious=False):
        page=self.browser.new_page(viewport={'width':width,'height':900});self.addCleanup(page.close)
        errors=[];page.on('pageerror',lambda e:errors.append(str(e)))
        web=Path(__file__).resolve().parents[1]/'web';page.set_content(re.sub(r'<(?:link|script)\b[^>]*?(?:></script>|>)','',(web/'blanca.html').read_text()));page.add_style_tag(path=str(web/'blanca.css'))
        page.evaluate('''({available,malicious})=>{window.calls=[];if(!crypto.randomUUID)Object.defineProperty(crypto,'randomUUID',{value:()=> '00000000-0000-4000-8000-000000000001'});window.fetch=async(url,opts={})=>{const p=url.replace('/api/v1/blanca','');window.calls.push({p,opts});let data,status=200;if(!available){status=503;data={error:'blanca_not_ready'}}else if(p==='/catalog'){data={mode:'TEST_ONLY',products:[{id:'p',name:malicious?'Test <img src=x onerror=alert(1)>':'Glow Serum · اختبار',collection:'GLOW',description:'منتج افتراضي للمعاينة فقط',price:12500,available:6,revision:1},{id:'q',name:'Roots Oil · اختبار',collection:'STRONG',description:'منتج افتراضي للمعاينة فقط',price:12000,available:6,revision:1}],offers:[{code:'PICK4',title:'PICK 4, PAY 400',quantity:4,fixed_total:40000,collection:'',revision:1}]}}else if(p==='/account')data={customer_linked:true};else if(p==='/orders')data={orders:[]};else if(p==='/checkout'){data={id:'fixture-order',total:40000,channel:'ONLINE_STORE'}}else if(p==='/affiliate')data={status:'active',code:'a'.repeat(32),rate_bps:2000,estimated_commission:8000,reserved_requests:0,available_to_request:8000,orders:[],requests:[]};else if(p==='/management')data={products:[{id:'p',name:'Fixture product',published:false,online_price:null,collection:'',description:'',image_url:'',revision:0}],offers:[],partners:[],orders:[]};else data={ok:true};return new Response(JSON.stringify(data),{status});}}''',{'available':available,'malicious':malicious})
        script=(web/'blanca.js').read_text().replace("location.pathname.endsWith('/affiliate')?'affiliate':location.pathname.endsWith('/manage')?'management':'store'",repr(mode)).replace('location.origin',"'https://blanca-fixture.invalid'")
        page.add_script_tag(content=script);return page,errors
    def test_store_cart_and_offer(self):
        page,errors=self.page('store',1280);page.locator('.product').first.wait_for();self.assertEqual(page.locator('.product img').count(),0)
        for _ in range(4):page.locator('.product').first.get_by_role('button').click()
        page.locator('#offer').select_option('PICK4');self.assertFalse(page.locator('#checkout').is_disabled());self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=innerWidth+2'))
        if os.environ.get('MADAR_SCREENSHOTS'):page.screenshot(path=str(Path(os.environ['MADAR_SCREENSHOTS'])/'store-fixture.png'),full_page=True)
        page.locator('#checkout').click();page.locator('#notice').get_by_text('fixture-order',exact=False).wait_for();calls=page.evaluate('window.calls.filter(c=>c.p==="/checkout").map(c=>({body:JSON.parse(c.opts.body),key:c.opts.headers["Idempotency-Key"]}))');self.assertEqual(calls[0]['body']['lines'][0]['qty'],4);self.assertEqual(calls[0]['body']['offer']['expected_total'],40000);self.assertTrue(calls[0]['key']);self.assertFalse(errors,errors)
    def test_catalog_text_is_not_html(self):
        page,errors=self.page('store',390,malicious=True);page.locator('.product').first.wait_for();self.assertIn('<img',page.locator('.product').first.inner_text());self.assertEqual(page.locator('.product img').count(),0);self.assertFalse(errors,errors)
    def test_affiliate_and_management_mobile(self):
        for mode,selector in [('affiliate','#partner'),('management','#manage')]:
            page,errors=self.page(mode,390);page.locator(selector+' .panel').first.wait_for();self.assertTrue(page.evaluate('document.documentElement.scrollWidth<=innerWidth+2'));self.assertFalse(errors,errors)
            if os.environ.get('MADAR_SCREENSHOTS'):page.screenshot(path=str(Path(os.environ['MADAR_SCREENSHOTS'])/(mode+'-fixture.png')),full_page=True)
    def test_unavailable_store_no_checkout(self):
        page,errors=self.page('store',390,False);page.locator('#notice').get_by_text('الكتالوج المركزي',exact=False).wait_for();self.assertTrue(page.locator('#store').is_hidden());self.assertTrue(page.locator('#checkout').is_disabled());self.assertFalse(errors,errors)
