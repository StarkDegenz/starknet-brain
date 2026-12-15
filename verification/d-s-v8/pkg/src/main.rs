use circuit_common::preprocessed::PreprocessedCircuit;
use circuit_prover::prover::{BaseColumnPool,SimdBackend,prove_circuit_assignment_with_channel};
use circuit_verifier::statement::{all_circuit_components,circuit_component_log_sizes};
use circuits::{context::{Context,Var},ivalue::{NoValue,IValue},utils::le_u32s_from_bytes,ops::{add,mul,sub,eq,Guess},wrappers::{U16Wrapper,M31Wrapper,U32Wrapper},simd::Simd,blake::{m31_to_u32,blake2s_u32s}};
use stwo::core::{fields::{m31::M31,qm31::QM31},vcs_lifted::blake2_merkle::Blake2sMerkleChannel,pcs::PcsConfig,fri::FriConfig};
use std::{fs,collections::HashMap};
use sha2::{Sha256,Digest};
use serde_json::Value;
type C=Context<QM31>;
type V=Var;
type Rows=Vec<Vec<V>>;
const MODEL:&str="8167d0e231a73f58917211db19f7774bbe1378f5be48e081adecd0eb5c8521f1";
struct Tensor{w:Vec<i64>,e:Vec<i64>}
struct Model{sha:[u8;32],act:HashMap<String,i64>,t:HashMap<String,Tensor>,ex:Vec<i64>,rs:Vec<i64>}
fn model()->Model{
 let [meta,w,e,t]=["manifest.json","weights.bin","scales.bin","tables.bin"].map(|f|fs::read(format!("ds-final/{f}")).unwrap());
 let mut h=Sha256::new();for a in [&meta,&w,&e,&t]{h.update(a)}
 let digest=h.finalize(); assert_eq!(format!("{digest:x}"),MODEL);
 let j:Value=serde_json::from_slice(&meta).unwrap();
 let mut tensors=HashMap::new();
 for a in j["tensors"].as_array().unwrap(){
 let idx=|k:&str|a[k].as_u64().unwrap() as usize;
 let size=|k:&str|a[k].as_array().unwrap().iter().map(|x|x.as_u64().unwrap() as usize).product::<usize>();
 let read=|b:&[u8],i,n|b[i..i+n].iter().map(|x|*x as i8 as i64).collect();
 tensors.insert(a["name"].as_str().unwrap().trim_end_matches(".weight").to_string(),Tensor{w:read(&w,idx("offset"),size("shape")),e:read(&e,idx("exponentOffset"),size("exponentShape"))});
 }
 let mut act:HashMap<String,i64>=serde_json::from_value(j["act"].clone()).unwrap();
 act.insert("token".into(),-10);
 Model{sha:digest.into(),act,t:tensors,ex:t[..512].chunks_exact(2).map(|p|i16::from_le_bytes(p.try_into().unwrap()) as i64).collect(),rs:t[512..].chunks_exact(4).map(|p|i32::from_le_bytes(p.try_into().unwrap()) as i64).collect()}
}
fn k(c:&mut C,n:i64)->V{assert!(n.abs()<1073741824);c.constant(M31::from(n as i32).into())}
fn val(c:&C,v:V)->i64{
 let [a,b,d,e]=c.get(v).to_m31_array();assert_eq!(b.0|d.0|e.0,0);
 let x=a.0 as i64;if x>=1073741824{x-2147483647}else{x}
}
fn plus(c:&mut C,x:V,b:i64)->V{let y=k(c,b);add(c,x,y)}
fn times(c:&mut C,x:V,b:i64)->V{let y=k(c,b);mul(c,x,y)}
fn u16wire(c:&mut C,x:i64)->V{*U16Wrapper::from(u16::try_from(x).unwrap()).guess(c).get()}
fn small(c:&mut C,x:V){let w=u16wire(c,val(c,x));eq(c,x,w)}
// Both slacks are nonnegative. For large intervals both must be below 2^29.
fn slack(c:&mut C,x:V,b:i64){
 if b<65536 {small(c,x);return}
 let n=val(c,x);assert!(n>=0 && n<1<<29);
 let lo=u16wire(c,n&65535);let hi=u16wire(c,n>>16);
 let cap=plus(c,hi,65536-8192);small(c,cap);
 let t=times(c,hi,65536);let z=add(c,t,lo);eq(c,z,x)
}
fn range(c:&mut C,x:V,l:i64,h:i64){
 assert!(l<=h && l<=val(c,x)&&val(c,x)<=h && h-l<1<<29,"{} not in {l}..{h}",val(c,x));
 let a=plus(c,x,-l);let t=k(c,h);let b=sub(c,t,x);slack(c,a,h-l);slack(c,b,h-l);
}
// Fixed divisors. q*d stays below 1.074e9. Both slacks constrain the Euclidean remainder.
fn div(c:&mut C,x:V,d:i64)->V{
 assert!((1..=67108864).contains(&d));
 if d==1{return x;}
 let n=val(c,x);assert!(n.abs()<500000000);
 let q=n.div_euclid(d);
 let y=if (16384..=32768).contains(&d){
 let a=u16wire(c,q+32768);plus(c,a,-32768)
 }else{
 let a=circuits::ops::guess(c,M31::from(q as i32).into());
 let bound=(600000000/d).min(10000000);range(c,a,-bound,bound);a
 };
 let t=times(c,y,d);let r=sub(c,x,t);range(c,r,0,d-1);y
}
fn shift(c:&mut C,x:V,s:i64)->V{
 if s>=0{return times(c,x,1<<s)}
 let d=1<<(-s);let a=plus(c,x,d/2);div(c,a,d)
}
fn bit(c:&mut C,b:bool)->V{
 let x=circuits::ops::guess(c,M31::from(b as u32).into());let a=mul(c,x,x);eq(c,a,x);x
}
// Compute max(a,b) with an unsigned distance witness. Tie may select either input.
fn max2(c:&mut C,a:V,b:V,bound:i64)->V{
 let t=bit(c,val(c,a)>=val(c,b)); let d=sub(c,a,b);
 let p=mul(c,d,t);let twice=add(c,p,p);let abs=sub(c,twice,d);
 slack(c,abs,bound);add(c,b,p)
}
fn clip(c:&mut C,x:V,lo:i64,hi:i64)->V{
 let l=k(c,lo);let h=k(c,hi);let a=max2(c,x,l,10000000);
 let b=max2(c,a,h,10000000);let d=sub(c,a,b);add(c,d,h)
}
// Partition unity along the binary expansion. Constrain the index to the selected leaf.
fn selectors(c:&mut C,x:V,bits:usize)->Vec<V>{
 let n=val(c,x);assert!((0..1<<bits).contains(&n));
 let mut v=vec![c.one()];let mut r=c.zero();
 for i in (0..bits).rev(){
 let b=bit(c,(n>>i)&1!=0);let t=add(c,r,r);r=add(c,t,b);
 let mut next=vec![];
 for a in v{let p=mul(c,a,b);next.push(sub(c,a,p));next.push(p)}
 v=next
 }
 eq(c,x,r);v
}
fn lut(c:&mut C,x:V,table:&[i64])->V{
 assert_eq!(table.len(),256);
 let mask=selectors(c,x,8);let t:Vec<_>=table.iter().map(|&a|k(c,a)).collect();
 dot(c,&mask,&t)
}
fn dot(c:&mut C,a:&[V],b:&[V])->V{
 assert_eq!(a.len(),b.len());let mut sum=c.zero();
 for (&x,&y) in a.iter().zip(b){let p=mul(c,x,y);sum=add(c,sum,p)}sum
}
fn linear(c:&mut C,m:&Model,p:&str,x:&Rows,src:i64,res:Option<(&Rows,i64)>)->Rows{
 let t=&m.t[p];let width=x[0].len();let dst=m.act[p];
 assert_eq!(t.w.len(),width*t.e.len());
 let coeff:Vec<_>=t.w.iter().map(|&a|k(c,a)).collect();
 let mut out=vec![Vec::with_capacity(t.e.len());x.len()];
 // Pack four positions into the four M31 coordinates. Each weight is a base-field scalar.
 for (g,chunk) in x.chunks(4).enumerate(){
 let mut inputs=Vec::with_capacity(width);
 for col in 0..width{
 let vs:Vec<_>=chunk.iter().map(|r|M31Wrapper::new_unsafe(r[col])).collect();
 inputs.push(Simd::pack(c,&vs).get_packed()[0]);
 }
 for (j,w) in coeff.chunks_exact(width).enumerate(){
 let a=dot(c,&inputs,w);
 let packed=Simd::from_packed(vec![a],chunk.len());
 for (lane,v) in Simd::unpack(c,&packed).into_iter().enumerate(){
 let i=g*4+lane;let mut y=shift(c,v,t.e[j]+src-dst);
 if let Some((r,e))=res{let z=shift(c,r[i][j],e-dst);y=add(c,y,z)}
 if p!="token"{y=clip(c,y,-127,127)}
 out[i].push(y);
 }
 }
 }
 out
}
fn newton(c:&mut C,a:V,u:V)->V{
 const B:i64=16384;
 let top=div(c,a,B);let prod=times(c,top,B);let low=sub(c,a,prod);
 let mut digits=vec![low,top];
 for _ in 0..2{
 let mut carry=c.zero();let mut next=vec![];
 for d in digits{let p=mul(c,d,u);let z=add(c,p,carry);carry=div(c,z,B);
 let t=times(c,carry,B);next.push(sub(c,z,t));}
 next.push(carry);digits=next;
 }
 let mut carry=c.zero();
 for &d in &digits[..3]{let p=mul(c,d,u);let a=sub(c,carry,p);carry=div(c,a,B)}
 let v=times(c,u,3);let w=plus(c,v,1);let t=add(c,carry,w);let p=mul(c,digits[3],u);let z=sub(c,t,p);
 let v=div(c,z,2);range(c,v,1,17000);v
}
fn norm(c:&mut C,m:&Model,p:&str,x:&Rows)->Rows{
 let t=&m.t[p];
 x.iter().map(|row|{
 let en=dot(c,row,row);let dbl=add(c,en,en);let z0=plus(c,dbl,m.act[&format!("eps:{p}")]);
 let one=c.one();let z=max2(c,z0,one,4200000);
 let s=(val(c,z).ilog2()/2) as i64;
 let sw=u16wire(c,s);range(c,sw,0,10);
 let mask=selectors(c,sw,4);
 let mut a=c.zero();let mut scale=c.zero();let mut base=c.zero();
 for i in 0..=10{
 let t=times(c,mask[i],1<<i);scale=add(c,scale,t);
 let t=times(c,mask[i],1<<(2*i));base=add(c,base,t);
 let sel=mul(c,z,mask[i]);
 let t=if i<=7{times(c,sel,1<<(14-2*i))}else{div(c,sel,1<<(2*i-14))};
 a=add(c,a,t);
 }
 let d=sub(c,z,base);slack(c,d,4200000);
 let h=times(c,base,4);let d=sub(c,h,z);let d=plus(c,d,-1);slack(c,d,4200000);
 let offset=plus(c,a,-16384);let idx=div(c,offset,192);
 let u=lut(c,idx,&m.rs);
let v=newton(c,a,u);
 row.iter().enumerate().map(|(j,&r)|{
 let xv=mul(c,r,v);let y=times(c,xv,t.w[j]);
 // Exact rounded division by 2^(shift+s) in two bounded stages.
 let fixed=9+m.act[p]-t.e[j];assert!((9..=16).contains(&fixed));
 let t=div(c,y,1<<fixed);
 let q=val(c,t).div_euclid(val(c,scale));
 let qw=circuits::ops::guess(c,M31::from(q as i32).into());
 range(c,qw,-600000,600000);
 let prod=mul(c,qw,scale);let rem=sub(c,t,prod);small(c,rem);
 let d=sub(c,scale,rem);let d=plus(c,d,-1);small(c,d);
 let w=plus(c,qw,1);let h=div(c,w,2);
 clip(c,h,-127,127)
 }).collect()
 }).collect()
}
fn attention(c:&mut C,m:&Model,p:&str,y:&Rows)->Rows{
 let den=1<<(-2*m.act[p]-2);
 let mut ret=vec![Vec::with_capacity(128);y.len()];
 for (i,row) in y.iter().enumerate(){
 for h in (0..128).step_by(32){
 let q=&row[h..h+32];
 // All causal keys and values are the original QKV wires, including the current position.
 let scores:Vec<V>=y[..=i].iter().map(|r|dot(c,q,&r[128+h..160+h])).collect();
 let peak=scores.iter().copied().reduce(|a,b|max2(c,a,b,1032256)).unwrap();
 let mut total=c.zero();let mut weights=vec![];
 for s in scores{
 let delta=sub(c,peak,s);
 let rounded=plus(c,delta,den/2);let raw=div(c,rounded,den);
 let idx=clip(c,raw,0,255);
 let w=lut(c,idx,&m.ex);total=add(c,total,w);weights.push(w)
 }
 let half=div(c,total,2);let n=val(c,total);
 let probs:Vec<_>=weights.iter().map(|&w|{
 let scaled=times(c,w,512);let num=add(c,scaled,half);
 let q=val(c,num)/n;let v=u16wire(c,q);range(c,v,0,512);
 let prod=mul(c,v,total);let r=sub(c,num,prod);
 let diff=sub(c,total,r);let upper=plus(c,diff,-1);
 slack(c,r,1800000);slack(c,upper,1800000);v
 }).collect();
 for j in h..h+32{
 let vs:Vec<_>=y[..=i].iter().map(|r|r[256+j]).collect();
 let mix=dot(c,&vs,&probs);let v=shift(c,mix,-9);
 ret[i].push(clip(c,v,-127,127));
 }
 }
 }
 ret
}
fn embed(c:&mut C,m:&Model,p:&str,index:V)->Vec<V>{
 let t=&m.t[p];
 if p=="position"{
 let i=val(c,index) as usize;
 return t.w[i*128..i*128+128].iter().map(|&w|{let v=k(c,w);shift(c,v,t.e[i]-m.act["embed"])}).collect()
 }
 let mask=selectors(c,index,7);
 (0..128).map(|j|{
 let col:Vec<_>=(0..128).map(|i|{
 let a=t.w[i*128+j];let d=1<<(m.act["embed"]-t.e[i]);k(c,(a+d/2).div_euclid(d))
 }).collect();dot(c,&mask,&col)
 }).collect()
}
fn argmax(c:&mut C,row:&[V],winner:V,active:V){
 let mask=selectors(c,winner,7);let best=dot(c,row,&mask);
 let mut later=c.one();
 for (j,&score) in row.iter().enumerate(){
 later=sub(c,later,mask[j]);let gap=sub(c,best,score);
 let d=sub(c,gap,later);let checked=mul(c,active,d);range(c,checked,0,16516096);
 }
}
fn check_mutation(fc:&circuits::context::FinalizedContext<QM31>,probes:&[(&str,V)]){
 let mut copy=fc.values().to_vec();
 for (name,v) in probes {
 let old=copy[v.idx];copy[v.idx]=old+QM31::from(1u32);
 assert!(fc.circuit().check(&copy).is_err(),"accepted {name}");
 copy[v.idx]=old;println!("REJECT {name}");
 }
}
fn main(){
 let m=model();
 let mut c=C::new(8);
 let mut probes=vec![];
 let mut message:Vec<U32Wrapper<V>>=b"DSV8".iter().chain(&m.sha).map(|&b|U32Wrapper::const_u32(&mut c,b as u32)).collect();
 let mut ids=vec![];
 let input=fs::read("claim.bin").unwrap();assert_eq!(input.len(),26);
 // The digest binds both lengths and the unique zero-padded representation.
 let p=u16wire(&mut c,input[0] as i64);let n=u16wire(&mut c,input[1] as i64);
 range(&mut c,p,1,23);range(&mut c,n,1,23);
 let total=add(&mut c,p,n);range(&mut c,total,2,24);
 let start=selectors(&mut c,p,5);let stop=selectors(&mut c,total,5);
 message.push(m31_to_u32(&mut c,p));message.push(m31_to_u32(&mut c,n));
 let mut active=vec![];let mut begun=c.zero();let mut ended=c.zero();let zero=c.zero();
 for (i,&byte) in input[2..].iter().enumerate(){
 let id=u16wire(&mut c,byte as i64);
 begun=add(&mut c,begun,start[i]);ended=add(&mut c,ended,stop[i]);
 // The two one-hot prefix sums make exactly p..p+n prediction targets.
 active.push(sub(&mut c,begun,ended));
 let padding=mul(&mut c,ended,id);eq(&mut c,padding,zero);
 ids.push(id);message.push(m31_to_u32(&mut c,id));
 }
 probes.push(("prompt_length",p));probes.push(("output_length",n));
 probes.push(("active_boundary",active[input[0] as usize]));
 probes.push(("prompt",ids[0]));probes.push(("first_prediction",ids[input[0] as usize]));
 probes.push(("final_slot",ids[23]));
 let mut x=vec![];
 for (i,&id) in ids[..23].iter().enumerate(){
 let a=embed(&mut c,&m,"token",id);let pos=k(&mut c,i as i64);
 let b=embed(&mut c,&m,"position",pos);
 x.push(a.into_iter().zip(b).map(|(u,v)|{let sum=add(&mut c,u,v);clip(&mut c,sum,-127,127)}).collect());
 }
 let mut ex=m.act["embed"];
 for i in 0..4{
 let p=format!("blocks.{i}");
 let n1=format!("{p}.n1");let key=format!("{p}.attn.qkv");let out=format!("{p}.attn.out");
 let nx=norm(&mut c,&m,&n1,&x);
 let qkv=linear(&mut c,&m,&key,&nx,m.act[&n1],None);
 if i==0{
 probes.push(("cache_key",qkv[1][132]));
 probes.push(("cache_value",qkv[8][264]));
 probes.push(("weight",k(&mut c,m.t[&key].w[0])));
 }
 let y=attention(&mut c,&m,&key,&qkv);
 x=linear(&mut c,&m,&out,&y,m.act[&key],Some((&x,ex)));ex=m.act[&out];
 let n2=format!("{p}.n2");let up=format!("{p}.ff.up");let down=format!("{p}.ff.down");
 let nx=norm(&mut c,&m,&n2,&x);
 let mut u=linear(&mut c,&m,&up,&nx,m.act[&n2],None);
 let mid=m.act[&format!("{p}.ff.square")];
 for row in &mut u{for v in row{
 let pos=clip(&mut c,*v,0,127);let square=mul(&mut c,pos,pos);
 let a=shift(&mut c,square,2*m.act[&up]-mid);
 *v=clip(&mut c,a,0,127)
 }}
 x=linear(&mut c,&m,&down,&u,mid,Some((&x,ex)));ex=m.act[&down];
 println!("LAYER {i} {:?}",c.stats);
 }
 let nx=norm(&mut c,&m,"norm",&x);
 let scores=linear(&mut c,&m,"token",&nx,m.act["norm"],None);
 for i in 0..23{argmax(&mut c,&scores[i],ids[i+1],active[i+1])}
 probes.push(("decoder_score",scores[22][66]));
 let values:Vec<Vec<_>>=scores.iter().map(|s|s.iter().map(|&v|val(&c,v)).collect()).collect();
 fs::write("scores.json",serde_json::to_vec(&values).unwrap()).unwrap();
 let size=message.len()*4;
 let hash=blake2s_u32s(&mut c,message,size);
 c.set_outputs(&hash.iter().map(|x|*x.get()).collect::<Vec<_>>());
 let mut fc=c.finalize(false);
 fc.validate_circuit();
 check_mutation(&fc,&probes);
 let pre=PreprocessedCircuit::preprocess_circuit(&mut fc);
 fc.validate_circuit();
 println!("VALID {} log {}",fc.values().len(),pre.trace_log_size());
 if std::env::args().nth(1).as_deref()!=Some("prove"){return;}
 let layout=pre.preprocessed_trace.log_sizes();
 let log=pre.trace_log_size();
 let cfg=PcsConfig{fri_config:FriConfig::new(26,0,1,70,4),trace_lifting_log_size:log+1,preprocessed_lifting_log_size:log+1};
 println!("PROVING {:?}",cfg);
 let cp=prove_circuit_assignment_with_channel::<Blake2sMerkleChannel>(fc.values(),&pre,&BaseColumnPool::<SimdBackend>::new(),cfg).unwrap();
 let root:[u32;8]=le_u32s_from_bytes(cp.stark_proof.proof.commitments[0].0);
 let output:[u32;8]=cp.claim.output_values.iter().map(|x|x.unpack_u32()).collect::<Vec<_>>().try_into().unwrap();
 println!("HASH {:?} OUTPUT {:?}",cp.circuit_hash,output);
 let sizes=circuit_component_log_sizes(&all_circuit_components::<NoValue>(),&layout);
 fs::write("root.meta",serde_json::to_vec(&(layout.iter().map(|(k,v)|(&k.id,*v)).collect::<Vec<_>>(),cfg,root,output)).unwrap()).unwrap();
 let felts=circuit_cairo_serialize::prepare_circuit_proof_for_cairo_verifier(cp,&sizes);
 let hex:Vec<_>=felts.iter().map(|f|format!("0x{f:x}")).collect();
 fs::write("root.json",serde_json::to_vec(&hex).unwrap()).unwrap();
 println!("DONE");
}
