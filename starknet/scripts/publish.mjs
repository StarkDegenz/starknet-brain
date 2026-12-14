// Owner CLI. Dry-run never accesses credentials and sends only query-version requests.
import {publicationRPC,mainRPC} from './transport.mjs'
import {parseArgs} from 'node:util'
import fs from 'node:fs'
import {setTimeout as delay} from 'node:timers/promises'
import {hash} from 'starknet'
import {bundle,resources,request,udc} from './tx.mjs'
import {networks,chain} from '../../web/reader/reader.mjs'
import {check} from '../../web/reader/format.mjs'
import {hex} from '../../web/reader/poseidon.mjs'
const {values:arg}=parseArgs({options:{
 network:{type:'string'},'max-fee-strk':{type:'string'},'dry-run':{type:'boolean'},send:{type:'boolean'}
}})
const network=arg.network,send=!!arg.send
check(Object.hasOwn(networks,network)&&send!==!!arg['dry-run'],'choose --network and exactly one of --dry-run or --send')
const {plan,classes,ops}=bundle(network)
const url=new URL(process.env.STARKNET_RPC||(network==='mainnet'?mainRPC:networks[network][0]))
check(network==='devnet'?url.protocol==='http:'&&url.hostname==='127.0.0.1':url.protocol==='https:','invalid RPC transport')
check(!url.username&&!url.password&&!url.hash,'invalid RPC URL')
const rpc=publicationRPC(url)
const account=process.env.STARKNET_ACCOUNT
check(/^0x[0-9a-f]{1,63}$/i.test(account)&&BigInt(account)>0n,'Set STARKNET_ACCOUNT to a deployed Cairo 1 account address')
const dir='receipts/'+network,file=dir+'/receipts.json'
const decimal=n=>n/10n**18n+'.'+String(n%10n**18n).padStart(18,'0')
function capFri(x){
 check(/^\d{1,15}(\.\d{1,18})?$/.test(x),'--max-fee-strk requires a decimal amount')
 const [a,b='']=x.split('.')
 return BigInt(a+b.padEnd(18,'0'))
}
const cap=arg['max-fee-strk']===undefined&&!send?null:capFri(arg['max-fee-strk'])
function limits(q){
 check(q.unit==='FRI','fee unit')
 let cost=0n,expected=0n
 const bounds={}
 for(const g of resources){
  const qty=BigInt(q[g+'_consumed']),price=BigInt(q[g+'_price'])
  check(qty>=0n&&price>=0n,'negative fee')
  expected+=qty*price
  // Allow for validation omitted by SKIP_VALIDATE. Zero L1 gas is normal in BLOB mode.
  const a=(qty*11n+9n)/10n+(g==='l2_gas'?10000000n:0n)
  const p=(price*5n+3n)/4n
  check(a<2n**64n&&p<2n**128n,'bounds overflow')
  bounds[g]={max_amount:hex(a),max_price_per_unit:hex(p)}
  cost+=a*p
 }
 check(expected===BigInt(q.overall_fee)&&expected>0n&&cost>=expected,'invalid quote')
 return {bounds,cost,expected}
}
function digest(i,tx){
 const resourceBounds=Object.fromEntries(resources.map(g=>[g,
  {max_amount:BigInt(tx.resource_bounds[g].max_amount),max_price_per_unit:BigInt(tx.resource_bounds[g].max_price_per_unit)}]))
 const args={senderAddress:account,version:'0x3',chainId:chain(network),nonce:BigInt(tx.nonce),
  resourceBounds,tip:0n,accountDeploymentData:[],paymasterData:[],nonceDataAvailabilityMode:0,feeDataAvailabilityMode:0}
 return i%2?hash.calculateInvokeTransactionHash({...args,compiledCalldata:tx.calldata}):
  hash.calculateDeclareTransactionHash({...args,classHash:plan.classes[i>>1].classHash,compiledClassHash:tx.compiled_class_hash})
}
const journal=fs.existsSync(file)?JSON.parse(fs.readFileSync(file)):{network,account,root:plan.root,rows:[]}
check(journal.network===network&&journal.root===plan.root&&journal.account===account,'receipt identity mismatch')
function save(){
 if(!send)return
 fs.writeFileSync(file+'.new',JSON.stringify(journal,null,2)+'\n',{mode:0o600,flush:true})
 fs.renameSync(file+'.new',file)
}
async function settle(row){
 for(let attempt=0;attempt<90;attempt++){
  let r
  try{r=await rpc('starknet_getTransactionReceipt',[row.hash])}
  catch(e){if(e.code!==29)throw e}
  if(r&&['ACCEPTED_ON_L2','ACCEPTED_ON_L1'].includes(r.finality_status)){
   check(BigInt(r.transaction_hash)===BigInt(row.hash)&&r.actual_fee.unit==='FRI'&&
    BigInt(r.actual_fee.amount)<=BigInt(row.maxFri)&&Number.isSafeInteger(r.block_number),'invalid receipt')
   Object.assign(row,{block:r.block_number,blockHash:r.block_hash,feeFri:BigInt(r.actual_fee.amount).toString(),
    status:r.execution_status,finality:r.finality_status})
   save()
   check(row.status==='SUCCEEDED','reverted transaction, inspect journal')
   return
  }
  await delay(2000)
 }
 throw Error('unresolved hash, no automatic rebroadcast')
}
async function exists(method,params,missing){
 try{return await rpc(method,params)}catch(e){if(e.code!==missing)throw e;return null}
}
async function publish(){
 check(BigInt(await rpc('starknet_chainId'))===BigInt(chain(network)),'wrong chain')
 if(network==='devnet')check(typeof await rpc('devnet_getConfig')==='object','Devnet required')
 for(const [i,c] of plan.classes.entries()){
  const cls=classes[i],abi=JSON.parse(cls.abi)
  check(hash.formatSpaces(JSON.stringify(abi))===cls.abi&&
    hash.computeSierraContractClassHash({...cls,abi})===c.classHash&&
    hash.calculateContractAddressFromHash(plan.salt,c.classHash,[],0)===c.address,'artifact drift')
 }
 let spent=0n
 for(const row of journal.rows){
  check(Number.isInteger(row.i)&&row.i>=0&&row.i<ops.length,'unknown operation')
  check(digest(row.i,request(ops[row.i],account,row.nonce,row.bounds))===row.hash,'receipt hash mismatch')
  await settle(row)
  spent+=BigInt(row.feeFri)
 }
 const block=await rpc('starknet_getBlockWithTxHashes',['latest']),id={block_hash:block.block_hash}
 check(BigInt(await rpc('starknet_getClassHashAt',[id,udc]))===0x1b2df6d8861670d4a8ca4670433b2418d78169c2947f46dc614e69f333745c8n,'UDC class mismatch')
 const nonce=BigInt(await rpc('starknet_getNonce',[id,account]))
 const pending=[]
 for(const [i,c] of plan.classes.entries()){
  const declared=await exists('starknet_getClass',[id,c.classHash],28)
  const deployed=await exists('starknet_getClassHashAt',[id,c.address],20)
  if(deployed!==null)check(declared&&BigInt(deployed)===BigInt(c.classHash),'unexpected deployed class')
  if(!declared)pending.push(i*2)
  if(!deployed)pending.push(i*2+1)
 }
 check(!journal.rows.some(r=>pending.includes(r.i)),'receipt and current state disagree')
 const batch=pending.map((i,j)=>request(ops[i],account,nonce+BigInt(j)))
 const quotes=batch.length?await rpc('starknet_estimateFee',[batch,['SKIP_VALIDATE'],id]):[]
 check(quotes.length===pending.length,'partial fee quote')
 let maximum=spent,estimate=spent
 const queue=quotes.map((q,j)=>{
  const {cost,bounds,expected}=limits(q)
  const i=pending[j],tx=request(ops[i],account,nonce+BigInt(j),bounds)
  maximum+=cost;estimate+=expected
  console.log(i,tx.type,'estimated',decimal(expected),'bounded',decimal(cost),'STRK')
  return {i,tx,bounds,cost}
 })
 console.log(JSON.stringify({network,block:block.block_number,blockHash:block.block_hash,root:plan.root,
  spentSTRK:decimal(spent),estimatedTotalSTRK:decimal(estimate),maxTotalSTRK:decimal(maximum),remaining:queue.length}))
 check(cap===null||maximum<=cap,'total resource bounds exceed cap; no new transaction')
 if(!send||!queue.length)return
 check(cap>0n,'positive cap required')
 if(network==='mainnet'){
  check(cap<=135n*10n**18n,'mainnet release limit is 135 STRK')
  const [low,high]=await rpc('starknet_call',[{
   contract_address:'0x04718f5a0fc34cc1af16a1cdee98ffb20c31f5cd61d6ab07201858f4287c938d',
   entry_point_selector:hash.getSelectorFromName('balanceOf'),calldata:[account]
  },'latest'])
  check(BigInt(low)+(BigInt(high)<<128n)>=maximum-spent,'insufficient STRK for remaining fee bounds')
 }
 check(BigInt(await rpc('starknet_getNonce',['pre_confirmed',account]))===nonce,'nonce changed')
 const {authorize}=await import('./owner.mjs')
 for(const {i,tx,bounds,cost} of queue){
  const c=plan.classes[i>>1],h=digest(i,tx)
  tx.signature=authorize(h)
  const row={i,action:tx.type,classHash:c.classHash,address:c.address,hash:h,nonce:tx.nonce,
   bounds,maxFri:cost.toString(),status:'PENDING'}
  journal.rows.push(row)
  save() // journal before I/O, never blindly resubmit after an ambiguous failure
  const method=i%2?'starknet_addInvokeTransaction':'starknet_addDeclareTransaction'
  const sent=await rpc(method,[tx])
  check(BigInt(sent.transaction_hash)===BigInt(h),'unexpected transaction hash')
  console.log(i,h)
  await settle(row)
  console.log(row.status,row.block,decimal(BigInt(row.feeFri)),'STRK')
 }
}
let lock
try{
 if(send){
  fs.mkdirSync(dir,{recursive:true})
  lock=fs.openSync(file+'.lock','wx')
 }
 await publish()
}catch(e){
 console.error('Stopped:',e.name==='SyntaxError'?'bad JSON':e.message.slice(0,200))
 process.exitCode=1
}finally{
 if(lock!==undefined){fs.closeSync(lock);fs.unlinkSync(file+'.lock')}
}
