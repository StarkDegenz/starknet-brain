import {constants,hash} from 'starknet'
import {readFileSync} from 'node:fs'
import {hex} from '../../web/reader/poseidon.mjs'
export const udc=constants.UDC.ADDRESS
export const resources=['l1_gas','l1_data_gas','l2_gas']
export const query='0x100000000000000000000000000000003'
export function bundle(network){
 const main=network==='mainnet'
 const file=main?'anchor-mainnet.json':'anchor.json'
 const plan=JSON.parse(readFileSync(new URL('../../web/reader/'+file,import.meta.url)))
 const dir='../target/'
 const classes=plan.classes.map(c=>JSON.parse(readFileSync(new URL(dir+c.name+'.json',import.meta.url))))
 const ops=plan.classes.flatMap((c,i)=>[
  {type:'DECLARE',contract_class:classes[i],compiled_class_hash:c.compiled},
  {type:'INVOKE',calldata:['0x1',udc,hash.getSelectorFromName(constants.UDC.ENTRYPOINT),'0x4',c.classHash,plan.salt,'0x0','0x0']}
 ])
 return {plan,classes,ops}
}
export function request(op,address,nonce,bounds){
 const tx={...op,sender_address:address,nonce:hex(nonce),signature:[],version:bounds?'0x3':query,
  nonce_data_availability_mode:'L1',fee_data_availability_mode:'L1',tip:'0x0',
  account_deployment_data:[],paymaster_data:[],resource_bounds:bounds??
  Object.fromEntries(resources.map(k=>[k,{max_amount:'0x0',max_price_per_unit:'0x0'}]))}
 if(op.type==='DEPLOY_ACCOUNT'){
  delete tx.sender_address
  delete tx.account_deployment_data
 }
 return tx
}
