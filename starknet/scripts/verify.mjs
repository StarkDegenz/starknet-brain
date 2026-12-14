import fs from 'node:fs'
import {parseArgs} from 'node:util'
import {readChain,rpcFor,networks,reproduce} from '../../web/reader/reader.mjs'
import Brain from '../../web/reader/decoder.js'
import {check,names} from '../../web/reader/format.mjs'
import {sha} from '../../web/reader/poseidon.mjs'
const {values:{network,all}}=parseArgs({options:{network:{type:'string'},all:{type:'boolean'}}})
check(Object.hasOwn(networks,network),'choose --network devnet|sepolia|mainnet')
const read=path=>fs.readFileSync(new URL('../../'+path,import.meta.url))
const plan=JSON.parse(read(network==='mainnet'?'web/reader/anchor-mainnet.json':'web/reader/anchor.json'))
const endpoints=all?networks[network]:[process.env.STARKNET_RPC||networks[network][0]]
for(const endpoint of endpoints){
 const url=new URL(endpoint)
 check(network==='devnet'?url.hostname==='127.0.0.1':url.protocol==='https:','bad endpoint')
 const {files,block_hash,block_number}=await readChain(plan,network,rpcFor(url),read('web/reader/decoder.js'))
 for(const name of names)check(Buffer.from(files[name]).equals(read('exports/ds-final/'+name)),name+' bytes differ')
 const digest=await sha(Buffer.concat(names.map(n=>files[n])))
 check(plan.container===digest,'wrong container')
 const model=await Brain.load(files,plan.manifest)
 const cases=await reproduce(model,plan,read('exports/ds-final/REFERENCE.json'),console.log)
 console.log(JSON.stringify({network,host:url.hostname,block_hash,block_number,root:plan.root,container:digest,
  outputHashes:cases.map(c=>c.sha256),result:'PASS'}))
}
