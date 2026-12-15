const el = id => document.getElementById(id)
const prompt = el('prompt'), button = el('generate'), example = el('example')
const chain=el('from-chain')
chain.checked=false
chain.onchange=()=>{
  stop('Source changed. Verify the model to continue.')
  field('origin',chain.checked?'D-S · Mainnet RPC':'D-S · bundled copy')
  field('score-status','Replay to compare all 128 scores locally.')
  el('scores').classList.remove('matched')
}
const prompts = ['The AIR defines the transition','We obtain such an isomorphism ','Human dignity demands that per','The value alpha is the result ','We conjecture the soundness er']
const replay = el('replay')
let worker, index=0, ready=false, mode='', replayText='', matched=false
function field(id,value,ok=false){
  el(id).textContent=value
  el(id).classList.toggle('ok',ok)
}
function message(text){
  el(mode==='replay'?'score-status':'progress').textContent=text
}
function controls(){
  const busy=Boolean(mode)
  chain.disabled=busy
  const testing=mode==='replay'
  prompt.readOnly=example.disabled=el('new-prompt').disabled=busy&&!testing
  el('more').disabled=busy
  button.disabled=testing
  replay.disabled=busy&&!testing
  button.textContent=busy&&!testing?'stop':ready?'generate':'verify & generate'
  replay.textContent=testing?'cancel':'replay “th”'
}
function stop(reason){
  worker?.terminate()
  worker=null
  ready=false
  field('integrity','unchecked')
  field('checks','0 / 5')
  if(mode==='replay') field('progress','Verify the model to generate text.')
  message(reason)
  mode=''
  controls()
}
function run(){
  const testing=mode==='replay'
  if(mode==='start'){
    el('prefix').textContent=prompt.value
    el('continuation').textContent=''
    el('result').hidden=false
    el('result-actions').hidden=true
  }
  message(testing?'Comparing all 128 scores…':'Generating on this device…')
  const input=mode==='more'?el('result').textContent.slice(-96):prompt.value
  worker.postMessage({prompt:testing?'th':input,replay:testing})
}
function receive({data}){
  if(data.error) return stop('Local check failed · '+data.error+'. Try again.')
  if(data.progress) message(data.progress)
  if(data.root){
    if(chain.checked) field('origin','D-S · Mainnet block '+data.block)
    if(data.root!==el('root-value').dataset.root)return stop('Model fingerprint mismatch.')
    field('integrity','verified',true)
  }
  if(data.ready){
    ready=true
    field('checks','5 / 5 exact',true)
    run()
  }
  if(data.scores){
    matched=JSON.stringify(data.scores)===JSON.stringify(recorded)
    if(!matched)return stop('Score mismatch. Check the local files.')
  }
  if(data.byte!==undefined){
    const c=String.fromCharCode(data.byte)
    if(mode==='replay')replayText+=c
    else el('continuation').append(c)
  }
  if(data.done===undefined)return
  if(mode==='replay'){
    if(!matched||data.done!==1||replayText!=='e')return stop('Replay mismatch.')
    message('th → e · all 128 scores match the recorded run.')
    el('scores').classList.add('matched')
    field('progress','Model verified · 5/5 checks passed.')
  }else{
    el('result-actions').hidden=false
    message('5/5 checks passed · '+el('continuation').textContent.length+' bytes generated locally.')
  }
  mode=''
  controls()
}
function start(action){
  if(mode)return stop('Stopped. Try again when ready.')
  if(action==='start'&&!/^[\x00-\x7f]{1,256}$/.test(prompt.value)){
    prompt.focus()
    return message('Use 1–256 ASCII characters. Replace accents or emoji.')
  }
  mode=action
  if(mode==='replay'){
    matched=false
    replayText=''
    el('scores').classList.remove('matched')
  }
  controls()
  if(ready)return run()
  message(chain.checked?'Reading Mainnet weights…':'Checking bundled weights and Poseidon root…')
  try{
    const w=worker=new Worker(new URL(chain.checked?'./chain-worker.mjs':'./brain-worker.mjs',import.meta.url),{type:'module'})
    w.onmessage=event=>{if(worker===w)receive(event)}
    w.onerror=()=>{if(worker===w)stop('Reader unavailable. Reload the page and retry.')}
    w.postMessage({load:true})
  }catch{stop('Cannot start the reader. Use HTTPS and a supported browser.')}
}
prompt.oninput=()=>{
  el('result').hidden=el('result-actions').hidden=true
  field('progress',ready?'Model verified · 5/5 checks passed.':'First run checks the model on this device.')
}
el('run').onsubmit=e=>{e.preventDefault();start('start')}
example.onclick=()=>{prompt.value=prompts[++index%prompts.length];prompt.oninput()}
el('new-prompt').onclick=()=>{prompt.value='';prompt.oninput();prompt.focus()}
el('more').onclick=()=>start('more')
replay.onclick=()=>start('replay')
el('copy-text').onclick=async()=>{
  try{
    await navigator.clipboard.writeText(el('result').textContent)
    field('copy-text','copied')
    field('copy-result','Text copied')
    setTimeout(()=>field('copy-text','copy text'),1600)
  }catch{
    const range=document.createRange()
    range.selectNodeContents(el('result'))
    const selection=getSelection()
    selection.removeAllRanges()
    selection.addRange(range)
    field('progress','Text selected. Copy it manually.')
  }
}
controls()
prompt.oninput()
const checksum = 'a71d333fcf4f1d83e135b71c95849904a5a9189e0f60598599e5120d5828607f'
const bundle = el('bundle')
const note = el('bundle-status')
const sepoliaKit = el('sepolia-kit')
const sepoliaChecksum = '7adca6074f31cd18f9526f5625cc82c4a4b2661c806778ec9323aa4cdf8c0f56'
const files = [...document.querySelectorAll('[data-proof]')]
async function hashOf(bytes) {
  const digest = new Uint8Array(await crypto.subtle.digest('SHA-256',bytes))
  return Array.from(digest,x=>x.toString(16).padStart(2,'0')).join('')
}
async function download(file, sepolia = false) {
  const name = sepolia ? 'DS-PROOF2-Sepolia.zip' : 'DS-Stwo.zip'
  for (const b of [bundle,sepoliaKit,...files]) b.disabled = true
  note.textContent = 'checking the proof archive…'
  try {
    const response = await fetch('./' + name, {cache:'no-store'})
    if (!response.ok) throw Error()
    let bytes = await response.arrayBuffer()
    if (await hashOf(bytes) !== (sepolia ? sepoliaChecksum : checksum)) throw Error()
    if (file) {
      // Offsets are for this SHA-pinned ZIP only. Never inflate an untrusted archive.
      const {start,size,length} = file.dataset
      const part = new Blob([bytes.slice(+start,+start + +size)])
      bytes = await new Response(part.stream().pipeThrough(new DecompressionStream('deflate-raw'))).arrayBuffer()
      if (bytes.byteLength !== +length || await hashOf(bytes) !== file.nextElementSibling.textContent) throw Error()
    }
    const link = document.createElement('a')
    link.href = URL.createObjectURL(new Blob([bytes], {type:file?'application/json':'application/zip'}))
    link.download = file ? file.dataset.proof + '.json' : name
    link.click()
    setTimeout(() => URL.revokeObjectURL(link.href), 60000)
    note.textContent = link.download + ' · SHA-256 matched. This checks file integrity only.'
  } catch {
    note.textContent = 'download blocked. check your connection or try the full archive over HTTPS.'
  } finally { for (const b of [bundle,sepoliaKit,...files]) b.disabled = false }
}
sepoliaKit.onclick = () => download(null, true)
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
