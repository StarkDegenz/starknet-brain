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
  el('more').hidden = true
  el('result').hidden = true
  idle(reason)
}
function idle(message) {
  busy = prompt.readOnly = el('new-prompt').disabled = example.disabled = false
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
  if (data.scores) {
    if (!replay || JSON.stringify(data.scores) !== JSON.stringify(recorded)) {
      el('score-status').textContent = 'replay mismatch'
      return reset('score mismatch')
    }
    el('score-status').textContent = '128 / 128 scores match · mainnet weights replayed locally'
    el('scores').classList.add('matched')
  }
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
  if (data.done) el('more').hidden = false
  if (data.done) idle(data.done + ' bytes generated locally · greedy decoding')
}
prompt.oninput = () => {
  el('more').hidden = true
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
  el('more').hidden = true
  replay = event.submitter === el("replay")
  if (!/^[\x00-\x7f]{1,256}$/.test(prompt.value)) return status('use 1–256 ASCII characters')
  busy = prompt.readOnly = el('new-prompt').disabled = example.disabled = true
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

el('new-prompt').onclick = () => {
  prompt.value = ''
  prompt.oninput()
  prompt.focus()
}
el('more').onclick = () => {
  if (busy) return
  // Leave room for another 160 bytes inside the 256-byte context.
  prompt.value = (prompt.value + el('continuation').textContent).slice(-96)
  prompt.oninput()
  el('run').requestSubmit(button)
}
const checksum = 'a71d333fcf4f1d83e135b71c95849904a5a9189e0f60598599e5120d5828607f'
const bundle = el('bundle')
const note = el('bundle-status')
const instructions = note.textContent
const files = [...document.querySelectorAll('[data-proof]')]
async function hashOf(bytes) {
  const digest = new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))
  return Array.from(digest,x=>x.toString(16).padStart(2,'0')).join('')
}
async function download(file) {
  for (const b of [bundle,...files]) b.disabled = true
  note.textContent = 'checking the proof archive…'
  try {
    const response = await fetch('./DS-Stwo.zip', {cache:'no-store'})
    if (!response.ok) throw Error()
    let bytes = await response.arrayBuffer()
    if (await hashOf(bytes) !== checksum) throw Error()
    if (file) {
      // Offsets are for this SHA-pinned ZIP only. Never inflate an untrusted archive.
      const {start,size,length} = file.dataset
      const part = new Blob([bytes.slice(+start,+start + +size)])
      bytes = await new Response(part.stream().pipeThrough(new DecompressionStream('deflate-raw'))).arrayBuffer()
      if (bytes.byteLength !== +length || await hashOf(bytes) !== file.nextElementSibling.textContent) throw Error()
    }
    const link = document.createElement('a')
    link.href = URL.createObjectURL(new Blob([bytes], {type:file?'application/json':'application/zip'}))
    link.download = file ? file.dataset.proof + '.json' : 'DS-Stwo.zip'
    link.click()
    setTimeout(() => URL.revokeObjectURL(link.href), 60000)
    note.textContent = link.download + ' · checksum matched. ' + instructions
  } catch {
    note.textContent = 'download blocked. check your connection or try the full archive over HTTPS.'
  } finally { for (const b of [bundle,...files]) b.disabled = false }
}
bundle.onclick = () => download()
for (const file of files) file.onclick = () => download(file)

const recorded = [-18291,-18331,-18310,-18310,-18270,-18279,-18331,-18298,-18336,-18302,557,-18328,-18297,-18316,-18318,-18274,-18274,-18288,-18307,-18312,-18339,-18295,-18309,-18323,-18286,-18297,-18343,-18327,-18324,-18358,-18313,-18304,6251,-10339,-285,-7747,-18293,-5696,-10632,-2189,1977,-272,-2270,-3800,1709,-288,2496,-1735,-3899,-712,-1933,-5612,-4113,-4392,-5440,-6595,-5216,-5632,-1047,-2497,-7123,-6039,-6486,-8636,-16233,-3079,-2891,-3099,-4198,-2524,-4496,-4424,-5118,-2078,-3225,-2549,-5077,-3891,-3677,-3234,-1297,-4754,-2775,-1644,-5147,-2509,-4993,-5047,-4746,-4631,-2876,-3222,-3676,-5152,-4144,-4964,-4463,6167,-2224,598,626,7399,-1936,-1318,304,5316,-4744,-2677,-313,4481,1177,4148,-56,-1195,2094,2390,557,3282,-4167,-1124,-5261,449,-4365,-4217,-1680,-4814,-5688,-18301]
const top = recorded.map((score,i)=>({score,i})).sort((a,b)=>b.score-a.score).slice(0,5)
for (const {score,i} of top) {
  const row = document.createElement('div')
  const letter = document.createElement('span')
  letter.textContent = i===32 ? 'space' : String.fromCharCode(i)
  const bar = document.createElement('i')
  bar.style.width = score/top[0].score*100+'%'
  const rail = document.createElement('span')
  rail.append(bar)
  row.append(letter,rail,score.toLocaleString('en-US'))
  el('scores').append(row)
}
