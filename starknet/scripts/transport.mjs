import {gzipSync} from 'node:zlib'
import {rpcFor} from '../../web/reader/reader.mjs'
export const mainRPC='https://starknet-mainnet.g.alchemy.com/starknet/version/rpc/v0_10/demo'
export function publicationRPC(url){
 const gzip=process.env.STARKNET_RPC_GZIP==='1'||new URL(url).href===mainRPC
 return rpcFor(url,(endpoint,init)=>{
  if(gzip&&init.body.length>100000){
   init.headers['content-encoding']='gzip'
   init.body=gzipSync(init.body)
  }
  return fetch(endpoint,init)
 })
}
