import {reproduce} from './reader/reader.mjs'
import {metadata, root as computeRoot} from './reader/format.mjs'
import {sha} from './reader/poseidon.mjs'

const root = '0x412a3158ed67e36d65621cc24e82f9d7723242483624423d1e08ed056756046'
const report = progress => postMessage({progress})
let model
async function get(path) {
  const response = await fetch(path, {cache:'no-store', credentials:'omit'})
  if (!response.ok) throw Error('missing release file')
  return new Uint8Array(await response.arrayBuffer())
}
async function load() {
  const [anchor, decoder, refs] = await Promise.all([
    get('reader/anchor-mainnet.json'), get('reader/decoder.js'), get('REFERENCE.json')
  ])
  if (await sha(anchor) !== 'a842f0cf464c45420c4678a131ae8df29e452acc8ec76e162a5f3a032c7c2bc6') throw Error('release pin mismatch')
  const plan = JSON.parse(new TextDecoder().decode(anchor))
  if (plan.root !== root) throw Error('root pin mismatch')
  report('checking local weights…')
  const bytes = await get('reader/model.bin')
  if (await sha(bytes) !== plan.container || await sha(decoder) !== plan.decoder) throw Error('local release mismatch')
  const manifest = bytes.slice(0,4102)
  const page = {...plan.classes[0],bytes}
  if (await computeRoot(await metadata(manifest,decoder,[page])) !== root) throw Error('root mismatch')
  postMessage({root})
  const files = {'manifest.json':manifest}
  let pos = manifest.length
  const spec = JSON.parse(new TextDecoder().decode(manifest))
  for (const name of ['weights.bin','scales.bin','tables.bin']) {
    files[name] = bytes.slice(pos,pos+spec.files[name].bytes)
    pos += spec.files[name].bytes
  }
  if (pos !== bytes.length) throw Error('invalid model size')
  const url = URL.createObjectURL(new Blob([decoder], {type:'text/javascript'}))
  try { await import(url) } finally { URL.revokeObjectURL(url) }
  const candidate = await globalThis.BrainV3.load(files, plan.manifest)
  await reproduce(candidate, plan, refs, report)
  model = candidate
  postMessage({ready:true})
}
self.onmessage = async ({data}) => {
  try {
    if (data.load) return await load()
    if (!model) throw Error('verification required')
    if (data.replay) {
      if (data.prompt !== 'th') throw Error('wrong replay prompt')
      postMessage({scores:Array.from(model.lastLogits('th'))})
    }
    let count = 0
    // Stay inside the learned context where possible. Always allow one next byte.
    const steps = data.replay ? 1 : Math.min(160, 257 - data.prompt.length)
    for (const byte of model.stream(data.prompt, steps)) {
      postMessage({byte})
      count++
    }
    postMessage({done:count})
  } catch (error) {
    model = null
    postMessage({error:error.message})
  }
}
