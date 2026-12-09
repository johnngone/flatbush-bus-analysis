"""Self-contained local UI smoke checks using a temporary HTTP server."""
from pathlib import Path
import json
from copy import deepcopy
from datetime import date, timedelta
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from playwright.sync_api import sync_playwright

ROOT=Path(__file__).resolve().parents[1]
ART=ROOT/'artifacts'
ART.mkdir(exist_ok=True)
baseline=json.loads((ROOT/'dist/data/hourly.json').read_text(encoding='utf-8'))
baseline['rows']=[r for r in baseline['rows'] if r['date']<='2026-12-07']
baseline['coverage']=[r for r in baseline.get('coverage',[]) if r['date']<='2026-12-07']
baseline['collection']={'mode':'archive','active':False}
current_payload=[baseline]
class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, *args): pass
server=ThreadingHTTPServer(('127.0.0.1',0),partial(QuietHandler,directory=str(ROOT/'dist')))
Thread(target=server.serve_forever,daemon=True).start()
base=f'http://127.0.0.1:{server.server_port}/'
with sync_playwright() as p:
    browser=p.chromium.launch(headless=True)
    context=browser.new_context(viewport={'width':1440,'height':1000},device_scale_factor=1)
    context.route('**/data/hourly.json?*',lambda route:route.fulfill(json=current_payload[0]))
    context.route('**/data/comparison-history.json',lambda route:route.fulfill(json=baseline))
    page=context.new_page()
    errors=[]
    page.on('pageerror',lambda e: errors.append(str(e)))
    page.goto(base,wait_until='networkidle')
    page.wait_for_function("document.querySelector('#status-label').textContent === 'IMPORTED ARCHIVE'")
    assert page.locator('#stat-s').inner_text()!='—'
    assert 'partial' in page.locator('#stat-s').inner_text()
    assert page.locator('#heatmap .heat-cell').count()==14*24
    assert page.locator('[data-change-cell]').count()==7*24
    page.locator('[data-change-cell="8"]').click()
    assert 'Monday' in page.locator('#change-detail').inner_text()
    assert 'Before /' in page.locator('#change-detail').inner_text()
    page.get_by_role('button',name='mph change',exact=True).click()
    assert page.locator('[data-change-cell="8"]').inner_text().endswith('%') is False
    page.select_option('#change-direction','N')
    assert 'Northbound' in page.locator('#change-detail').inner_text()
    page.locator('[data-change-cell="0"]').click()
    assert 'missing' in page.locator('#change-detail').inner_text()
    assert 'unavailable' in page.locator('[data-change-cell="0"]').get_attribute('class')
    page.locator('#before-end').fill('2026-11-09')
    page.locator('#before-end').dispatch_event('change')
    assert 'non-overlapping' in page.locator('#change-coverage-note').inner_text()
    page.get_by_role('button',name='Reset comparison',exact=True).click()
    page.get_by_role('button',name='% change',exact=True).click()
    page.select_option('#change-direction','S')
    with page.expect_download() as change_dl:
        page.get_by_role('button',name='Download change CSV',exact=True).click()
    change_dl.value.save_as(str(ART/'weekday-hour-changes.csv'))
    assert len((ART/'weekday-hour-changes.csv').read_text().splitlines())==169
    page.locator('.change-section').screenshot(path=str(ART/'comparison-desktop.png'))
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
    page.locator('.heat-cell.missing:not(.sampled):not(.excluded)').first.click()
    assert 'No collection samples' in page.locator('#cell-detail').inner_text()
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
    mobile.goto(base,wait_until='networkidle')
    assert mobile.evaluate('document.documentElement.scrollWidth <= innerWidth'), 'Mobile viewport overflows'
    mobile.screenshot(path=str(ART/'mobile.png'),full_page=True)
    # Default rolling dates follow new data; a manually selected range stays fixed.
    old_end=page.locator('#date-to').input_value()
    next_day=(date.fromisoformat(old_end)+timedelta(days=1)).isoformat()
    refreshed=deepcopy(baseline)
    refreshed['rows'] += [{**r,'date':next_day} for r in baseline['rows'] if r['date']==old_end]
    current_payload[0]=refreshed
    page.get_by_role('button',name='Refresh data',exact=True).click()
    page.wait_for_function('(d)=>document.querySelector("#date-to").value===d',arg=next_day)
    page.locator('#date-to').fill(old_end)
    page.locator('#date-to').dispatch_event('change')
    page.get_by_role('button',name='Refresh data',exact=True).click()
    page.wait_for_function('!document.querySelector("#refresh").disabled')
    assert page.locator('#date-to').input_value()==old_end
    assert not errors, errors
    print(json.dumps({'desktop':'passed','mobile':'passed','weekday_hour_comparison':'passed','comparison_period_validation':'passed','comparison_csv':'passed','filters':'passed','csv':'passed','refresh_failure_retains_data':'passed','default_dates_follow_updates':'passed','manual_dates_preserved':'passed','page_errors':errors}))
    browser.close()
server.shutdown()
server.server_close()
