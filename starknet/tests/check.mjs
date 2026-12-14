import fs from 'node:fs'
import assert from 'node:assert/strict'
import {verify,root,metadata,pack,names} from '../../web/reader/format.mjs'
import {sha} from '../../web/reader/poseidon.mjs'
import Brain from '../../web/reader/decoder.js'
const read=fs.readFileSync
const {registry,page}=JSON.parse(read('target/trace.json'))
const plan=JSON.parse(read('../web/reader/anchor.json'))
const decoder=read('../web/reader/decoder.js')
const accept=(reg,words)=>verify(plan.root,reg,decoder,async()=>words)
const files=await accept(registry,page)
const modified=page.slice()
modified[300]=BigInt(modified[300])^1n
await assert.rejects(accept(registry,modified),/page digest/)
console.log('PASS reject one flipped byte')
await assert.rejects(accept(registry,page.slice(0,-1)),/truncated/)
console.log('PASS reject truncation')
const meta=registry.slice()
meta[4]=0n
await assert.rejects(accept(meta,page),/commitment/)
console.log('PASS reject changed model ID')
// The release has one page. Make a valid pair of equal-sized pages from the
// identical real bytes to isolate order rejection from length rejection.
const b=Buffer.concat(names.map(n=>files[n])),size=b.length/2
const parts=[0,1].map(i=>({classHash:i+1,address:i+3,bytes:b.subarray(i*size,(i+1)*size)}))
const data=await metadata(files['manifest.json'],decoder,parts)
const pin=await root(data)
const pair=parts.map(p=>{const w=pack(p.bytes);return [w.length,...w]})
const twin=swap=>verify(pin,[pin,data.length,...data],decoder,async(a,c,i)=>pair[i^swap])
await twin(0);await assert.rejects(twin(1),/page digest/)
console.log('PASS reject swapped pages (two-page fixture, real bytes)')
const vectors=JSON.parse(read(0,'utf8'))
const model=await Brain.load(files,plan.manifest)
const ref=read('../exports/ds-final/REFERENCE.json')
assert.equal(await sha(ref),plan.reference)
for(const c of JSON.parse(ref).cases){
 const out=model.generate(c.prompt,160)
 assert.deepEqual(Buffer.from(out),Buffer.from(c.output))
 assert.equal(await sha(out),c.outputSHA256)
 console.log('PASS 160 output bytes',c.outputSHA256)
}
assert.equal(vectors.length,8)
for(const {prompt,logits} of vectors){
 assert.equal(logits.length,128)
 assert.deepEqual([...model.lastLogits(Uint8Array.from(prompt))],logits)
}
console.log('PASS JS = int_ref.py = REFERENCE 5/5, JS = int_ref.py 1024/1024 logits')
