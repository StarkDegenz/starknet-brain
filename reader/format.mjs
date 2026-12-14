import {sha,prepare,H,hex} from './poseidon.mjs'
export const names=['manifest.json','weights.bin','scales.bin','tables.bin']
export const check=(b,m)=>{if(!b)throw Error(m)}
export function pack(bytes){
 const words=[]
 for(let i=0;i<bytes.length;i+=31){
  let n=0n
  for(let j=0;j<31;j++) n=(n<<8n)+BigInt(bytes[i+j]??0)
  words.push(n)
 }
 return words
}
export function unpack(words,len){
 check(words.length===Math.ceil(len/31),'wrong word count')
 const buf=new Uint8Array(words.length*31)
 words.forEach((v,i)=>{
  let w=BigInt(v)
  check(w>=0n&&w<1n<<248n,'not 31 bytes')
  for(let j=30;j>=0;j--){buf[i*31+j]=Number(w&255n);w>>=8n}
 })
 check(!buf.subarray(len).some(Boolean),'nonzero padding')
 return buf.slice(0,len)
}
export async function digest(bytes){
 const h=await sha(bytes)
 return [BigInt('0x'+h.slice(0,32)),BigInt('0x'+h.slice(32))]
}
export const header=[0x425241494en,1n,0x442d53n,31n,0n] // BRAIN, version, D-S, width, right zeros
export async function metadata(manifest,decoder,pages){
 const data=[...header,BigInt(pages.reduce((n,p)=>n+p.bytes.length,0)),BigInt(manifest.length),
  ...pack(manifest),...await digest(decoder),BigInt(pages.length)]
 for(const [i,p] of pages.entries())
  data.push(BigInt(i),BigInt(p.bytes.length),BigInt(p.classHash),BigInt(p.address),...await digest(p.bytes))
 return data
}
export async function root(data){await prepare();return hex(H(...data))}
export async function verify(pin,registry,decoder,getPage){
 const [value,count,...data]=registry.map(BigInt)
 check(data.length<=512&&BigInt(data.length)===count&&hex(value)===pin&&await root(data)===pin,'registry commitment mismatch')
 check(header.every((x,i)=>data[i]===x),'format mismatch')
 const total=Number(data[5]),ml=Number(data[6])
 check(total===848518&&ml===4102,'D-S size mismatch')
 let k=7+Math.ceil(ml/31)
 const manifest=unpack(data.slice(7,k),ml)
 check((await digest(decoder)).every(x=>data[k++]===x),'decoder mismatch')
 const num=Number(data[k++])
 check(num>0&&k+6*num===data.length,'page count mismatch')
 const buf=new Uint8Array(total)
 let offset=0
 for(let i=0;i<num;i++){
  const [index,len,cls,addr,hi,lo]=data.slice(k,k+6);k+=6
  check(index===BigInt(i)&&len>0n&&len<=BigInt(total-offset),'bad page order or length')
  const [n,...words]=await getPage(hex(addr),hex(cls),i)
  check(BigInt(n)===BigInt(words.length),'page truncated')
  const page=unpack(words,Number(len))
  const [h,l]=await digest(page)
  check(h===hi&&l===lo,'page digest mismatch')
  buf.set(page,offset);offset+=page.length
 }
 check(offset===total&&manifest.every((b,i)=>buf[i]===b),'manifest or total mismatch')
 const files={'manifest.json':manifest}
 const spec=JSON.parse(new TextDecoder('utf-8',{fatal:true}).decode(manifest))
 offset=ml
 for(const name of names.slice(1)){
  const {bytes,sha256}=spec.files[name]
  files[name]=buf.slice(offset,offset+bytes);offset+=bytes
  check(await sha(files[name])===sha256,'file digest mismatch')
 }
 check(offset===total,'unexpected trailing bytes')
 return files
}
