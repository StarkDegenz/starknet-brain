// Starknet Poseidon hash_many, with constants derived from the Hades seed.
// No network access or external JS dependencies. Reused from the local Tier 0 v2 tree implementation.
export const utf8=s=>new TextEncoder().encode(s)
export const hex=n=>'0x'+BigInt(n).toString(16)
export async function sha(b){
 const d=await crypto.subtle.digest('SHA-256',b)
 return [...new Uint8Array(d)].map(n=>n.toString(16).padStart(2,'0')).join('')
}
const P=(1n<<251n)+(17n<<192n)+1n
let ark
const cube=x=>x*x%P*x%P
export async function prepare(){
 if(!ark)ark=await Promise.all(Array.from({length:273},async(_,i)=>BigInt('0x'+await sha(utf8('Hades'+i)))%P))
}
function permute(a,b,c){
 for(let i=0;i<273;i+=3){
  a+=ark[i]; b+=ark[i+1]; c=cube(c+ark[i+2])
  if(i<12||i>=261){a=cube(a);b=cube(b)}
  const t=a+b+c
  a=(t+2n*a)%P; b=(t-2n*b)%P; c=(t-3n*c)%P
 }
 return [a,b,c]
}
export function H(...values){
 values.push(1n);if(values.length%2)values.push(0n)
 let a=0n,b=0n,c=0n
 for(let i=0;i<values.length;i+=2)[a,b,c]=permute(a+values[i],b+values[i+1],c)
 return (a+P)%P
}
