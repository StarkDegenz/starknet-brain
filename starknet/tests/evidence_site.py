"""From repo root with Chromium, playwright and mainnet RPC access."""
from shutil import which
from playwright.sync_api import sync_playwright
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from functools import partial
from pathlib import Path
import threading
s=ThreadingHTTPServer(('127.0.0.1',0),partial(SimpleHTTPRequestHandler,directory='web'))
threading.Thread(target=s.serve_forever,daemon=True).start()
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=which('chromium'))
 for w in [320,1440]:
  p=b.new_page(viewport=dict(width=w,height=920),reduced_motion='reduce')
  p.on('pageerror',lambda e: print('ERROR',e))
  p.goto(f'http://127.0.0.1:{s.server_port}/')
  assert p.evaluate('document.documentElement.scrollWidth <= innerWidth')
  with p.expect_download() as download:
   p.click('#bundle')
  assert download.value.path().read_bytes()==Path('web/DS-Stwo.zip').read_bytes()
  p.route('**/DS-Stwo.zip',lambda route:route.fulfill(body=b'corrupt'))
  p.click('#bundle')
  p.wait_for_function("document.querySelector('#bundle-status').textContent.includes('blocked')")
  print('PASS archive and rejection',w,flush=True)
  if w==1440:
   p.click('#replay')
   p.wait_for_function("document.querySelector('#progress').textContent.match(/matches the local|stopped/)!==null",timeout=120000)
   print(p.inner_text('#progress'),flush=True)
   assert p.inner_text('#continuation')=='e' and p.inner_text('#prefix')=='th'
  p.close()
 b.close()
