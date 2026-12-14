"""Optional Chromium end-to-end leg; only the loopback devnet endpoint is allowed."""
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import shutil
import sys
import threading
from playwright.sync_api import sync_playwright

class Public(SimpleHTTPRequestHandler):
    def do_GET(self):
        if not (self.path.startswith('/web/reader/') or self.path == '/exports/ds-final/REFERENCE.json') or '..' in self.path or '%' in self.path:
            self.send_error(404)
            return
        super().do_GET()

server = ThreadingHTTPServer(('127.0.0.1', 0), partial(Public, directory='..'))
threading.Thread(target=server.serve_forever, daemon=True).start()
try:
    with sync_playwright() as pw:
        browser = pw.chromium.launch(executable_path=shutil.which('chromium'))
        p = browser.new_page()
        p.on('pageerror', lambda e: print('Browser error',e,flush=True))
        p.route('http://127.0.0.1:5050/**',
                lambda r: r.continue_(url='http://127.0.0.1:'+str(int(sys.argv[1]))+'/'))
        p.goto(f'http://127.0.0.1:{server.server_port}/web/reader/')
        p.select_option('#network','devnet')
        p.click('#load')
        p.wait_for_function("!document.getElementById('load').disabled",timeout=90000)
        status = p.inner_text('#status')
        assert '5/5 exact' in status, status
        p.click('#tamper')
        p.wait_for_function("document.getElementById('result').textContent.includes('Rejected')")
        print('PASS Chromium reader 5/5 and tamper rejection',flush=True)
        browser.close()
finally:
    server.shutdown()
