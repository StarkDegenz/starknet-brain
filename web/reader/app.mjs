import {readChain,rpcFor,reproduce,networks} from './reader.mjs'
import {verify} from './format.mjs'
const el=id=>document.getElementById(id)
const status=m=>el('status').textContent=m
async function get(path){
 const r=await fetch(path,{cache:'no-store'})
 if(!r.ok)throw Error('Missing release file')
 return new Uint8Array(await r.arrayBuffer())
}
let model
el('network').onchange=()=>{el('demo').hidden=true;model=null;status('No deployment checked.')}
el('load').onclick=async()=>{
 el('network').onchange()
 el('network').disabled=el('load').disabled=true
 try{
  const network=el('network').value
  const [anchor,decoder,ref]=await Promise.all([network==='mainnet'?'anchor-mainnet.json':'anchor.json','decoder.js','../../exports/ds-final/REFERENCE.json'].map(get))
  const plan=JSON.parse(new TextDecoder().decode(anchor))
  let verified,registry,page
  const errors=[]
  for(const endpoint of networks[network]){
   status('Reading '+new URL(endpoint).hostname)
   const rpc=rpcFor(endpoint)
   try{
    verified=await readChain(plan,network,async(method,params)=>{
     const answer=await rpc(method,params)
     if(method==='starknet_call'){
      if(params[0].entry_point_selector===plan.registry)registry=answer
      else page=answer
     }
     return answer
    },decoder,status)
    break
   }catch(e){
    if(!(e.code||e instanceof TypeError||e.name==='TimeoutError'||e.message.startsWith('HTTP ')))throw e
    errors.push(e.message)
   }
  }
  if(!verified)throw Error(errors.join(' / '))
  // Import exactly the bytes whose digest is in the authenticated registry.
  const url=URL.createObjectURL(new Blob([decoder],{type:'text/javascript'}))
  try{await import(url)}finally{URL.revokeObjectURL(url)}
  const candidate=await globalThis.BrainV3.load(verified.files,plan.manifest)
  const outputs=await reproduce(candidate,plan,ref,status)
  el('examples').replaceChildren()
  for(const c of outputs){
   const item=document.createElement('pre'),p=document.createElement('strong')
   p.textContent=c.prompt;item.append(p,c.output);el('examples').append(item)
  }
  model=candidate
  el('prompt').value=outputs[0].prompt
  el('result').textContent=el('answer').textContent=''
  el('tamper').onclick=async()=>{
   const changed=page.slice()
   changed[300]=BigInt(changed[300])^1n
   try{await verify(plan.root,registry,decoder,async()=>changed);el('result').textContent='FAIL — mutation accepted'}
   catch(e){el('result').textContent='Rejected · '+e.message}
  }
  el('demo').hidden=false
  status(network+' · block '+verified.block_number+' · bytes verified · 5/5 exact\n'+plan.root)
 }catch(e){status('Stopped · '+e.message)}
 finally{el('network').disabled=el('load').disabled=false}
}
document.querySelector('form').onsubmit=e=>{
 e.preventDefault()
 try{el('answer').textContent=new TextDecoder().decode(model.generate(el('prompt').value,160))}
 catch(err){el('answer').textContent=err.message}
}
