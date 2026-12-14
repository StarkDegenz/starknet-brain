// Ephemeral devnet state only. The fork supplies one stateless relay at 0x888.
// All publication classes, class hashes, UDC deployments and reads run inside Devnet.
import {promisify} from 'node:util'
import {spawn,execFile,execFileSync} from 'node:child_process'
import {setTimeout as delay} from 'node:timers/promises'
import fs from 'node:fs'
import http from 'node:http'
import assert from 'node:assert/strict'
import {hash} from 'starknet'
import {bundle,request} from '../scripts/tx.mjs'
const {ops,plan}=bundle('devnet')
import {verify,names} from '../../web/reader/format.mjs'
const folder='target/fixture'
fs.mkdirSync(folder+'/src',{recursive:true})
fs.copyFileSync('Scarb.toml',folder+'/Scarb.toml')
fs.copyFileSync('tests/relay.cairo',folder+'/src/lib.cairo')
execFileSync('scarb',['--offline','build'],{cwd:folder})
const relay=JSON.parse(fs.readFileSync(folder+'/target/dev/weights_Relay.contract_class.json'))
delete relay.sierra_program_debug_info
const relayHash=hash.computeSierraContractClassHash(relay)
relay.abi=hash.formatSpaces(JSON.stringify(relay.abi))
const host='127.0.0.1',base=Number(process.env.SIM_PORT||15781)
const addr='0x888',url=p=>'http://'+host+':'+p
async function rpc(port,method,params=[]){
 const r=await fetch(url(port),{method:'POST',headers:{'content-type':'application/json'},
 body:JSON.stringify({id:1,jsonrpc:'2.0',method,params}),signal:AbortSignal.timeout(60000)})
 const text=await r.text()
 if(!r.ok)throw Error(text.slice(0,600))
 const data=JSON.parse(text)
 if(data.error)throw Error(JSON.stringify(data.error).slice(0,1000))
 return data.result
}
const state=new Map(),declared=new Map()
const proxy=http.createServer(async(req,res)=>{
 let body='';for await(const s of req)body+=s
 const {id,method,params}=JSON.parse(body)
 const reply={jsonrpc:'2.0',id}
 try{
  if(method==='starknet_getClassHashAt'&&state.has(BigInt(params.contract_address??params[1])))reply.result=state.get(BigInt(params.contract_address??params[1]))
  else if(method==='starknet_getClass'&&declared.has(BigInt(params.class_hash??params[1])))reply.result=declared.get(BigInt(params.class_hash??params[1]))
  else if(method==='starknet_getClassHashAt'&&BigInt(params.contract_address??params[1])===BigInt(addr))reply.result=relayHash
  else if(method==='starknet_getClass'&&BigInt(params.class_hash??params[1])===BigInt(relayHash))reply.result=relay
  else if(['starknet_chainId','starknet_specVersion','starknet_getBlockWithTxHashes','starknet_getClassHashAt',
  'starknet_getNonce','starknet_getStorageAt','starknet_getClass'].includes(method))
   reply.result=await rpc(base,method,params)
  else throw Error('unsupported')
 }catch{reply.error={code:method==='starknet_getClass'?28:20,message:'Contract not found'}}
 res.setHeader('content-type','application/json');res.end(JSON.stringify(reply))
})
const children=[]
async function start(port,extra=[]){
 const child=spawn('starknet-devnet',['--accounts','0','--host',host,'--port',String(port),...extra],{stdio:'ignore'})
 children.push(child)
 for(let i=0;i<100;i++){
  await delay(100)
  assert.equal(child.exitCode,null,'Devnet exited')
  try{await rpc(port,'starknet_specVersion');return}catch{}
 }
 throw Error('Devnet unavailable')
}
try{
 await start(base)
 await new Promise(resolve=>proxy.listen(base+1,host,resolve))
 await start(base+2,['--fork-network',url(base+1)])
 async function cli(args,port){
  const env={PATH:process.env.PATH,STARKNET_ACCOUNT:addr,STARKNET_RPC:url(port)}
  const r=await promisify(execFile)(process.execPath,args,{env,timeout:120000})
  console.log(r.stdout.trim())
 }
 if(!fs.existsSync('receipts/devnet/receipts.json'))await cli(['scripts/publish.mjs','--network','devnet','--dry-run'],base+2)
 const [p,r]=plan.classes
 const read={type:'INVOKE',calldata:['0x2',r.address,plan.registry,'0x0',p.address,plan.read,'0x0']}
 const queries=[...ops,read].map((o,i)=>request(o,addr,i))
 const rows=await rpc(base+2,'starknet_simulateTransactions',['latest',queries,['SKIP_VALIDATE','SKIP_FEE_CHARGE']])
 assert.equal(rows.length,5)
 for(const [i,{transaction_trace:t,fee_estimation:f}] of rows.entries()){
  assert(!t.execute_invocation?.revert_reason,t.execute_invocation?.revert_reason)
  console.log(i,t.type,'L2',Number(f.l2_gas_consumed),'L1 data',Number(f.l1_data_gas_consumed),'FRI',BigInt(f.overall_fee).toString())
  if(i===4)continue
  const c=plan.classes[i>>1]
  const diff=(i%2?t.state_diff.deployed_contracts:t.state_diff.declared_classes).find(d=>BigInt(d.class_hash)===BigInt(c.classHash))
  assert.equal(BigInt(diff.class_hash),BigInt(c.classHash))
  if(i%2)assert.equal(BigInt(diff.address),BigInt(c.address))
  else assert.equal(BigInt(diff.compiled_class_hash),BigInt(c.compiled))
 }
 const [reg,page]=rows[4].transaction_trace.execute_invocation.calls
 for(const [call,c] of [[reg,r],[page,p]]){
  assert.equal(BigInt(call.contract_address),BigInt(c.address))
  assert.equal(BigInt(call.class_hash),BigInt(c.classHash))
 }
 const files=await verify(plan.root,reg.result,fs.readFileSync('../web/reader/decoder.js'),async(address,cls)=>{
  assert.equal(address,p.address);assert.equal(cls,p.classHash);return page.result
 })
 for(const n of names)assert.deepEqual(Buffer.from(files[n]),fs.readFileSync('../exports/ds-final/'+n))
 fs.writeFileSync('target/trace.json',JSON.stringify({registry:reg.result,page:page.result}))
 console.log('PASS ephemeral UDC deploy + read-back, 848518 bytes. Cairo root',reg.result[0])
 // Rehydrate the observed deployment diff into a clean fork; rerun the real
 // read-only RPC client from a fresh process. No cached return values.
 for(const i of [1,3]){
  for(const d of rows[i].transaction_trace.state_diff.deployed_contracts)
   state.set(BigInt(d.address),d.class_hash)
  for(const d of rows[i-1].transaction_trace.state_diff.declared_classes)
   if(BigInt(d.class_hash)===BigInt(plan.classes[i>>1].classHash))declared.set(BigInt(d.class_hash),ops[i-1].contract_class)
 }
 await start(base+3,['--fork-network',url(base+1)])
 await cli(['scripts/verify.mjs','--network','devnet'],base+3)
 if(process.env.BROWSER_CHECK==='1')await promisify(execFile)('python3',['tests/browser.py',String(base+3)],{timeout:120000}).then(x=>console.log(x.stdout.trim()))
}finally{for(const child of children)child.kill();proxy.closeAllConnections();proxy.close()}
