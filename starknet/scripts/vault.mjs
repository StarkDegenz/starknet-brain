// Web3 Secret Storage v3, carrying a raw Stark scalar. Address metadata is separate.
import {createCipheriv,createDecipheriv,randomBytes,randomUUID,scryptSync,timingSafeEqual} from 'node:crypto'
import fs from 'node:fs'
import {homedir} from 'node:os'
import {join} from 'node:path'
import {keccak_256} from '@noble/hashes/sha3'
import {ec,hash} from 'starknet'
import {hex} from '../../web/reader/poseidon.mjs'
import {check} from '../../web/reader/format.mjs'

export const accountClass='0x05b4b537eaa2399e3aa99c4e2e0208ebd6c71bc1467938cd52c798c601e43564'
const encode=b=>Buffer.from(b).toString('hex')
const decode=s=>Buffer.from(s,'hex')
const kdf={n:131072,r:8,p:1,dklen:32}
function derive(pass,salt){
 return scryptSync(pass,salt,32,{N:kdf.n,r:8,p:1,maxmem:256*1024*1024})
}
function mac(k,b){return Buffer.from(keccak_256(Buffer.concat([k.subarray(16),b])))}
function encrypt(pass,secret){
 const salt=randomBytes(32),iv=randomBytes(16),k=derive(pass,salt)
 try{
  const c=createCipheriv('aes-128-ctr',k.subarray(0,16),iv)
  const b=Buffer.concat([c.update(secret),c.final()])
  return {version:3,id:randomUUID(),crypto:{cipher:'aes-128-ctr',cipherparams:{iv:encode(iv)},
   ciphertext:encode(b),kdf:'scrypt',kdfparams:{...kdf,salt:encode(salt)},mac:encode(mac(k,b))}}
 }finally{k.fill(0)}
}
function open(pass,box){
 const c=box.crypto
 check(box.version===3&&c.cipher==='aes-128-ctr'&&c.kdf==='scrypt'&&
  Object.entries(kdf).every(([name,v])=>c.kdfparams[name]===v),'Unexpected keystore format')
 const k=derive(pass,decode(c.kdfparams.salt)),b=decode(c.ciphertext)
 try{
  check(b.length===32&&timingSafeEqual(mac(k,b),decode(c.mac)),'Incorrect password or damaged keystore')
  const d=createDecipheriv('aes-128-ctr',k.subarray(0,16),decode(c.cipherparams.iv))
  return Buffer.concat([d.update(b),d.final()])
 }finally{k.fill(0)}
}
function identity(secret,network){
 const publicKey=ec.starkCurve.getStarkKey(secret)
 return {network,publicKey,classHash:accountClass,salt:publicKey,
  address:hash.calculateContractAddressFromHash(publicKey,accountClass,[publicKey],0)}
}
function privateFile(file){
 const stat=fs.lstatSync(file)
 check(stat.isFile()&&stat.nlink===1&&stat.uid===process.getuid()&&!(stat.mode&0o077),'Unsafe file permissions')
 return JSON.parse(fs.readFileSync(file))
}
export function localAccount(network){
 process.umask(0o077)
 check(network==='mainnet'||network==='devnet','Invalid local network')
 const dir=join(fs.realpathSync(homedir()),'.starknet-brain-'+network)
 const file=join(dir,'keystore.json'),meta=join(dir,'account.json')
 const create=!fs.existsSync(dir)
 if(create)fs.mkdirSync(dir,{mode:0o700})
 const stat=fs.lstatSync(dir)
 check(stat.isDirectory()&&stat.uid===process.getuid()&&!(stat.mode&0o077),'Unsafe wallet directory')
 const pass=fs.readFileSync(0)
 let secret
 try{
  check(pass.length>=16&&pass.length<=1024,'Password length must be 16 to 1024 bytes')
  if(create){
   const key=ec.starkCurve.utils.randomPrivateKey()
   const put=(name,data)=>fs.writeFileSync(name,JSON.stringify(data,null,2)+'\n',{mode:0o600,flag:'wx',flush:true})
   try{
    put(file,encrypt(pass,key))
    put(meta,identity(key,network))
   }finally{key.fill(0)}
  }
  secret=open(pass,privateFile(file))
  const id=identity(secret,network)
  check(JSON.stringify(id)===JSON.stringify(privateFile(meta)),'Account metadata mismatch')
  return {...id,dir,authorize(h){
   try{const {r,s}=ec.starkCurve.sign(h,secret);return [hex(r),hex(s)]}
   catch{throw Error('Local signature failed')}
  },close(){secret.fill(0)}}
 }catch(e){secret?.fill(0);throw e}
 finally{pass.fill(0)}
}
