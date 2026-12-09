"""Local UI smoke checks; run with the preview server already running."""
from pathlib import Path
import json
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
ART=ROOT/'artifacts'
ART.mkdir(exist_ok=True)
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True)
    page=browser.new_page(viewport={'width':1440,'height':1000},device_scale_factor=1)
    errors=[]
    page.on('pageerror',lambda e: errors.append(str(e)))
    page.goto('http://127.0.0.1:8765/',wait_until='networkidle')
    page.wait_for_function("document.querySelector('#status-label').textContent === 'IMPORTED ARCHIVE'")
    assert page.locator('#stat-s').inner_text()!='—'
    assert 'partial' in page.locator('#stat-s').inner_text()
    assert page.locator('#heatmap .heat-cell').count()==14*24
    page.screenshot(path=str(ART/'desktop.png'),full_page=True)
    page.get_by_role('button',name='Full 24 hours',exact=True).click()
    assert page.locator('#daily-title').inner_text()=='Day by day'
    assert page.locator('#hourly-chart circle').count()>20
    page.get_by_role('button',name='7 AM–7 PM',exact=True).click()
    assert 'partial' not in page.locator('#stat-s').inner_text()
    page.get_by_role('button',name='Custom',exact=True).click()
    page.select_option('#hour-from','0');page.select_option('#hour-to','6')
    assert 'No usable observations' in page.locator('#coverage-note').inner_text()
    assert page.locator('#stat-s').inner_text()=='—'
    page.get_by_role('button',name='Reset',exact=True).click()
    page.select_option('#day-type','weekend')
    assert 'Weekends' in page.locator('#filter-note').inner_text()
    page.get_by_role('button',name='Reset',exact=True).click()
    page.locator('.heat-cell:not(.missing):not(.excluded)').first.click()
    assert 'GPS pairs' in page.locator('#cell-detail').inner_text()
    with page.expect_download() as dl:
        page.get_by_role('button',name='Download CSV').click()
    dl.value.save_as(str(ART/'selection.csv'))
    assert 'night_or_day_start' in (ART/'selection.csv').read_text()
    # A failed refresh retains the already rendered charts and observations.
    before=page.locator('#stat-s').inner_text()
    page.route('**/data/hourly.json?*',lambda route:route.fulfill(status=503,body='Unavailable'))
    page.get_by_role('button',name='Refresh data',exact=True).click()
    page.wait_for_function("document.querySelector('#status-label').textContent.includes('REFRESH FAILED')")
    assert page.locator('#stat-s').inner_text()==before
    page.unroute('**/data/hourly.json?*')
    page.get_by_role('button',name='Refresh data',exact=True).click()
    page.wait_for_function("document.querySelector('#status-label').textContent === 'IMPORTED ARCHIVE'")
    mobile=browser.new_page(viewport={'width':390,'height':844},device_scale_factor=1)
    mobile.goto('http://127.0.0.1:8765/',wait_until='networkidle')
    assert mobile.evaluate('document.documentElement.scrollWidth <= innerWidth'), 'Mobile viewport overflows'
    mobile.screenshot(path=str(ART/'mobile.png'),full_page=True)
    assert not errors, errors
    print(json.dumps({'desktop':'passed','mobile':'passed','filters':'passed','csv':'passed','refresh_failure_retains_data':'passed','page_errors':errors}))
    browser.close()
