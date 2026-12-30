"""Run against local assets with a fixed simulated GitHub response and installed Chrome."""
import json
import shutil
import threading
import time
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from playwright.sync_api import sync_playwright

docs = Path(__file__).resolve().parents[1] / 'docs'
source = json.loads((docs/'team.json').read_bytes())
now = int(time.time())
source.update(source='hosted', runner='windows', interval=300, asOf=now,
              recentScans=[dict(start=now-i-45,at=now-i,runner='windows',marks=True,signals=True,coverage=True)
                           for i in (300,0)],
              radar=dict(asOf=now,opportunities=[],venues=[
                  dict(venue=n,listed=100,quoted=40,tight=25,complete=True,categories={'World':100},errors=[])
                  for n in ('Kalshi','Polymarket US')]))
server = ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory=str(docs)))
threading.Thread(target=server.serve_forever,daemon=True).start()
with sync_playwright() as p:
    browser = p.chromium.launch(executable_path=shutil.which('google-chrome'))
    for width,theme in ((1360,'dark'),(390,'light'),(320,'dark')):
        tab = browser.new_page(viewport={'width':width,'height':950},color_scheme=theme)
        errors = []
        tab.on('pageerror', lambda e: errors.append(str(e)))
        tab.set_default_timeout(8000)
        tab.route('https://raw.githubusercontent.com/**',
                  lambda r:r.fulfill(status=200,json=source,headers={'Access-Control-Allow-Origin':'*'}))
        tab.goto(f'http://127.0.0.1:{server.server_port}/#agents')
        tab.wait_for_selector('#scanMonitor')
        tab.wait_for_selector('#targetReport')
        monitor = tab.locator('.pulseGrid').inner_text()
        assert 'Windows PC' in monitor and '5m 0s' in monitor,monitor
        assert tab.locator('.portfolio .fund').count()==3
        assert tab.locator('.portfolio').inner_text().count('Since launch')==3
        tab.click('#scanBreakdown summary')
        tab.click('#modelBreakdown summary')
        assert 'Favorite tilt' in tab.locator('#targetReport').inner_text()
        assert tab.evaluate('document.documentElement.scrollWidth')<=width+1, width
        tab.click('button[data-ux=teamInfo]')
        assert 'Install-Market-Lab.cmd' in tab.locator('dialog').inner_text()
        tab.keyboard.press('Escape')
        tab.click('button[data-ux=teamOpen][data-val=target]')
        assert tab.locator('#activeTrades tbody tr').count()==2
        assert not errors,errors
        print('Verified scan monitor, P&L, model table, setup and positions at',width)
        tab.close()
    browser.close()
server.shutdown()
