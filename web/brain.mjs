const el = id => document.getElementById(id)
const prompt = el('prompt'), button = el('generate'), example = el('example')
const prompts = ['The AIR defines the transition','We obtain such an isomorphism ','Human dignity demands that per','The value alpha is the result ','We conjecture the soundness er']
let worker, index = 0, ready = false, busy = false
function status(message) { el('progress').textContent = message }
function field(id, value, ok=false) {
  el(id).textContent = value
  el(id).classList.toggle('ok', ok)
}
function reset(reason) {
  worker?.terminate()
  worker = null
  ready = false
  field('block','waiting')
  field('integrity','unchecked')
  field('checks','0 / 5')
  el('result').hidden = true
  idle(reason)
}
function idle(message) {
  busy = prompt.readOnly = example.disabled = false
  button.textContent = ready ? 'generate' : 'verify & generate'
  status(message)
}
function generate() {
  button.textContent = 'stop'
  el('prefix').textContent = prompt.value
  el('continuation').textContent = ''
  el('result').hidden = false
  status('generating in this browser…')
  worker.postMessage({prompt:prompt.value})
}
function receive({data}) {
  if (data.error) return reset('stopped · ' + data.error)
  if (data.progress) status(data.progress)
  if (data.root) {
    if (data.root !== el('root-value').dataset.root) return reset('displayed root mismatch')
    field('block','block ' + data.block)
    field('integrity','verified',true)
  }
  if (data.ready) {
    ready = true
    field('checks','5 / 5 exact',true)
    generate()
  }
  if (data.byte !== undefined) el('continuation').append(String.fromCharCode(data.byte))
  if (data.done) idle(data.done + ' bytes generated locally · greedy decoding')
}
prompt.oninput = () => {
  el('result').hidden = true
  status(ready ? 'verified · ready to generate' : 'fetches 848,518 bytes from mainnet')
}
example.onclick = () => {
  index = (index+1) % prompts.length
  prompt.value = prompts[index]
  prompt.oninput()
}
el('run').onsubmit = event => {
  event.preventDefault()
  if (busy) return reset('stopped · verify again to restart')
  if (!/^[\x00-\x7f]{1,256}$/.test(prompt.value)) return status('use 1–256 ASCII characters')
  busy = prompt.readOnly = example.disabled = true
  if (ready) return generate()
  button.textContent = 'cancel'
  status('opening mainnet reader…')
  try {
    worker = new Worker(new URL('./brain-worker.mjs', import.meta.url), {type:'module'})
    worker.onmessage = receive
    worker.onerror = () => reset('reader unavailable · check your connection and retry')
    worker.postMessage({load:true})
  } catch { reset('this browser cannot start the reader') }
}
button.disabled = false
prompt.oninput()
