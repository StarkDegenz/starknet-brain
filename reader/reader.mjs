import {check,verify} from './format.mjs'
import {sha,utf8} from './poseidon.mjs'
export const networks={
 sepolia:['https://starknet-sepolia-rpc.publicnode.com','https://starknet-sepolia.drpc.org'],
 mainnet:['https://starknet-rpc.publicnode.com','https://starknet-mainnet.g.alchemy.com/starknet/version/rpc/v0_10/demo'],
 devnet:['http://127.0.0.1:5050']
}
export const chain=network=>network==='mainnet'?'0x534e5f4d41494e':'0x534e5f5345504f4c4941'
export function rpcFor(url,transport=fetch){
 let counter=0
 return async(method,params=[])=>{
  const id=++counter
  const resp=await transport(url,{method:'POST',cache:'no-store',credentials:'omit',referrerPolicy:'no-referrer',
   headers:{'content-type':'application/json'},redirect:'error',signal:AbortSignal.timeout(90000),
   body:JSON.stringify({jsonrpc:'2.0',id,method,params})})
  check(resp.ok,'HTTP '+resp.status)
  const data=await resp.json()
  check(data.jsonrpc==='2.0'&&data.id===id,'invalid RPC response')
  if(data.error)throw Object.assign(Error(method+' RPC error '+data.error.code),{code:data.error.code})
  check(data.result!=null,'empty RPC result')
  return data.result
 }
}
export async function readChain(plan,network,rpc,decoder,progress=()=>{}){
 check(Object.hasOwn(networks,network)&&BigInt(await rpc('starknet_chainId'))===BigInt(chain(network)),'wrong network')
 const {block_hash,block_number}=await rpc('starknet_getBlockWithTxHashes',['latest'])
 check(Number.isSafeInteger(block_number)&&BigInt(block_hash)>0n,'expected accepted block')
 const block={block_hash}
 async function read(address,cls,selector){
  check(BigInt(await rpc('starknet_getClassHashAt',[block,address]))===BigInt(cls),'unexpected class')
  const result=await rpc('starknet_call',[{contract_address:address,entry_point_selector:selector,calldata:[]},block])
  check(Array.isArray(result)&&result.length<30000&&result.every(x=>typeof x==='string'&&/^0x[0-9a-f]{1,64}$/i.test(x)
   && BigInt(x)<(1n<<251n)+(17n<<192n)+1n),'invalid RPC felt')
  return result
 }
 progress('Registry · block '+block_number)
 const reg=plan.classes.at(-1)
 const raw=await read(reg.address,reg.classHash,plan.registry)
 const files=await verify(plan.root,raw,decoder,(a,c,i)=>{
  progress('Verifying page '+(i+1))
  return read(a,c,plan.read)
 })
 return {files,block_hash,block_number}
}
export async function reproduce(model,plan,ref,progress=()=>{}){
 check(await sha(ref)===plan.reference,'reference pin mismatch')
 const {cases}=JSON.parse(new TextDecoder().decode(ref))
 check(cases.length===5,'wrong number of references')
 const outputs=[]
 for(const [i,c] of cases.entries()){
  progress('Recitation '+(i+1)+' / 5')
  await new Promise(resolve=>setTimeout(resolve,0))
  const bytes=model.generate(c.prompt,160)
  const expected=utf8(c.output)
  check(bytes.length===expected.length&&bytes.every((x,j)=>x===expected[j])&&await sha(bytes)===c.outputSHA256,'reference mismatch')
  outputs.push({prompt:c.prompt,output:new TextDecoder().decode(bytes),sha256:c.outputSHA256})
 }
 return outputs
}
