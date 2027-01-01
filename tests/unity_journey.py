"""Run only against a local web/unity export containing the two QA files."""
from playwright.sync_api import sync_playwright
import sys
with sync_playwright() as pw:
    browser=pw.chromium.launch()
    p=browser.new_page()
    p.goto(sys.argv[1]+'/unity_visual.html')
    p.locator('pre').filter(has_text='PASS').wait_for(timeout=60000)
    print(p.locator('pre').inner_text())
    browser.close()
