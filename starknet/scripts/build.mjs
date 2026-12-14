import fs from 'node:fs'
import {execFileSync} from 'node:child_process'
import {fileURLToPath} from 'node:url'
import assert from 'node:assert/strict'
import {hash} from 'starknet'
import {names,pack,metadata,root} from '../../web/reader/format.mjs'
import {sha,hex} from '../../web/reader/poseidon.mjs'
process.chdir(fileURLToPath(new URL('../',import.meta.url)))
const web='../web/reader/',dir='../exports/ds-final/'
const read=p=>fs.readFileSync(p)
const version=execFileSync('scarb',['--version'],{encoding:'utf8'})
const main=process.argv.includes('--mainnet')
const compiler=main?'2.19.0':'2.22.0'
assert(version.includes('scarb '+compiler+' ')&&version.includes('cairo: '+compiler))
const work=main?'target/mainnet/':''
if(main){
 fs.mkdirSync(work+'src',{recursive:true})
 fs.writeFileSync(work+'Scarb.toml',read('Scarb.toml').toString().replace('=2.22.0','=2.19.0'))
}
const reference=read(dir+'REFERENCE.json'),ref=JSON.parse(reference)
const files=names.map(n=>read(dir+n))
for(const [i,n] of names.entries()){
 assert.equal(await sha(files[i]),ref.files[n].sha256)
 assert.equal(files[i].length,ref.files[n].bytes)
}
const bytes=Buffer.concat(files),decoder=read(web+'decoder.js')
assert.equal(bytes.length,848518)
const salt='0x425241494e2d442d532d7631'
function source(name,words){
 return read('src/'+name+'.cairo.in').toString().replace('@COUNT@',words.length)
 .replace('@WORDS@',words.map(hex).join(',\n'))
}
function compile(src){
 fs.writeFileSync(work+'src/lib.cairo',src)
 execFileSync('scarb',['--offline','build'],{cwd:work||'.',stdio:'inherit'})
}
function measure(name){
 const path=work+'target/dev/weights_'+name+'.'
 const raw=read(path+'contract_class.json'),contract=JSON.parse(raw)
 delete contract.sierra_program_debug_info
 const casm=JSON.parse(read(path+'compiled_contract_class.json'))
 assert.deepEqual(contract.abi.filter(x=>x.type==='function').map(x=>x.name),[name==='Registry'?'registry':'read_page'])
 const classHash=hash.computeSierraContractClassHash(contract)
 contract.abi=hash.formatSpaces(JSON.stringify(contract.abi))
 const info={name,classHash,address:hash.calculateContractAddressFromHash(salt,classHash,[],0),
 compiled:hash.computeCompiledClassHashBlake(casm),sierra:contract.sierra_program.length,
 casm:casm.bytecode.length,compact:Buffer.byteLength(JSON.stringify(contract)),debug:raw.length}
 assert(info.sierra<=81920&&info.casm<=81920&&info.compact<=4089446)
 fs.writeFileSync(work+'target/'+name+'.json',JSON.stringify(contract))
 return info
}
const page=source('page',pack(bytes))
compile(page)
const p=measure('DataPage')
const data=await metadata(files[0],decoder,[{...p,bytes}])
compile(page+source('registry',data))
assert.deepEqual(measure('DataPage'),p)
const plan={salt,root:await root(data),reference:await sha(reference),decoder:await sha(decoder),
 manifest:await sha(files[0]),container:await sha(bytes),read:hash.getSelectorFromName('read_page'),
 registry:hash.getSelectorFromName('registry'),classes:[p,measure('Registry')]}
const result=JSON.stringify(plan,null,2)+'\n'
const dest=web+(main?'anchor-mainnet.json':'anchor.json')
if(process.argv.includes('--write-anchor'))fs.writeFileSync(dest,result)
else assert.equal(read(dest).toString(),result,'Build differs from release pin')
console.log(result)
