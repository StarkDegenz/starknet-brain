"""Run from the repository root with Python Playwright, Chromium and public mainnet RPC access."""
from shutil import which
from playwright.sync_api import sync_playwright
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
from functools import partial
import threading,json
class Handler(SimpleHTTPRequestHandler):
 def log_message(self,*a):pass
s=ThreadingHTTPServer(('127.0.0.1',0),partial(Handler,directory='web'))
threading.Thread(target=s.serve_forever,daemon=True).start()
cases=json.load(open('exports/ds-final/REFERENCE.json'))['cases']
with sync_playwright() as pw:
 b=pw.chromium.launch(executable_path=which('chromium'))
 for w in [360,320,1440,390]:
  p=b.new_page(viewport=dict(width=w,height=920),reduced_motion='reduce')
  p.on('pageerror',lambda e: print('ERROR',e))
  p.on('console',lambda m: print(m.text[:130]) if m.type=='error' else None)
  errors=[]
  p.on('pageerror',lambda e: errors.append(str(e)))
  if w==360:
   def corrupt_page(route):
    # Instrument the worker's network boundary on loopback only.
    response=route.fetch()
    inject="""const originalFetch = self.fetch.bind(self)
self.fetch = async (...args) => {
  const response = await originalFetch(...args)
  if (args[1]?.method !== 'POST' || !response.ok) return response
  const obj = await response.clone().json()
  if (Array.isArray(obj.result) && obj.result.length > 1000) {
    obj.result[300] = '0x' + (BigInt(obj.result[300]) ^ 1n).toString(16)
    return Response.json(obj)
  }
  return response
}
"""
    route.fulfill(response=response,body=inject+response.text())
   p.context.route('**/brain-worker.mjs',corrupt_page)
  if w==320:
   def flip(route):
    data=bytearray(route.fetch().body());data[50]^=1
    route.fulfill(body=bytes(data),content_type='text/javascript')
   p.context.route('**/decoder.js',flip)
  if w==390:p.context.route('https://starknet-rpc.publicnode.com/**',lambda r:r.abort())
  p.goto(f'http://127.0.0.1:{s.server_port}/',wait_until='networkidle')
  p.click('#generate')
  p.wait_for_function("!document.getElementById('prompt').readOnly",timeout=125000)
  print(w,p.inner_text('#reader'),flush=True)
  assert p.evaluate('document.documentElement.scrollWidth')==w
  if w==360:
   assert 'page digest mismatch' in p.inner_text('#progress') and p.is_hidden('#result')
  elif w==320:
   assert 'decoder mismatch' in p.inner_text('#progress') and p.is_hidden('#result')
  else:
   assert p.text_content('#continuation')==cases[2]['output']
   p.click('#example');p.click('#generate')
   p.wait_for_function("!document.getElementById('prompt').readOnly")
   assert p.text_content('#continuation')==cases[4]['output']
   p.fill('#prompt','fri');p.click('#generate')
   p.wait_for_function("!document.getElementById('prompt').readOnly")
   assert len(p.text_content('#continuation'))==160
  assert not errors,errors
  print('PASS',w,flush=True)
  p.context.close()
 b.close()
