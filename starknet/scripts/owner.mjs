// Owner machine only. Single-signer Stark curve account using Cairo 1 calldata.
import {ec} from 'starknet'
import {hex} from '../../web/reader/poseidon.mjs'
export function authorize(digest){
 if(!/^0x[0-9a-f]{1,64}$/i.test(process.env.STARKNET_PRIVATE_KEY||''))throw Error('Missing local signing configuration')
 try{
  const {r,s}=ec.starkCurve.sign(digest,process.env.STARKNET_PRIVATE_KEY)
  return [hex(r),hex(s)]
 }catch{throw Error('Local authorization unavailable')}
}
