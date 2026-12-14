const el = id => document.getElementById(id)
const prompt = el('prompt'), button = el('generate'), example = el('example')
const prompts = ['The AIR defines the transition','We obtain such an isomorphism ','Human dignity demands that per','The value alpha is the result ','We conjecture the soundness er']
let replay = false, worker, index = 0, ready = false, busy = false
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
  worker.postMessage({prompt:prompt.value, replay})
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
  if (data.done && replay) {
    if (data.done !== 1 || el('continuation').textContent !== 'e') return reset('D-S replay mismatch')
    return idle('th → e · matches the local example · browser replay only')
  }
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
  replay = event.submitter === el("replay")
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

el('replay').onclick = event => {
  event.preventDefault()
  if (!busy) {
    prompt.value = 'th'
    prompt.oninput()
    el('run').requestSubmit(el('replay'))
  }
  el('reader').scrollIntoView({block:'center'})
}

const checksum = 'a71d333fcf4f1d83e135b71c95849904a5a9189e0f60598599e5120d5828607f'
const bundle = el('bundle')
const note = el('bundle-status')
const instructions = note.textContent
bundle.onclick = async () => {
  bundle.disabled = true
  note.textContent = 'checking the proof archive…'
  try {
    const response = await fetch('./DS-Stwo.zip', {cache:'no-store'})
    if (!response.ok) throw Error()
    const bytes = await response.arrayBuffer()
    const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))
    if (Array.from(digest, x => x.toString(16).padStart(2,'0')).join('') !== checksum) throw Error()
    const link = document.createElement('a')
    link.href = URL.createObjectURL(new Blob([bytes], {type:'application/zip'}))
    link.download = 'DS-Stwo.zip'
    link.click()
    setTimeout(() => URL.revokeObjectURL(link.href), 60000)
    note.textContent = 'archive checksum matched. ' + instructions
  } catch {
    note.textContent = 'could not authenticate the archive. download blocked. retry over HTTPS.'
  } finally { bundle.disabled = false }
}
