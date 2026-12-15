"""Run inside the extracted V4 kit with Python 3. No Stwo verification here."""
import hashlib, json, struct
from pathlib import Path
from statistics import median

def require(test, name):
    if not test:
        raise ValueError(name)

def check():
    for line in Path('SHA256SUMS').read_text().splitlines():
        digest, name = line.split('  ', 1)
        require(hashlib.sha256(Path(name).read_bytes()).hexdigest()==digest, name)
    r=json.loads(Path('report.json').read_text())
    prompt=b'Scalable, transparent, and post-quantum'
    seq=bytearray(prompt)
    state=hashlib.sha256(b'Starknet Brain v4'+prompt).digest()
    rows=r['verify']['positions']
    require(len(rows)==54 and r['prompt'].encode()==prompt,'prompt or count')
    for i,row in enumerate(rows):
        data=Path(f'results/{i:02}.i32').read_bytes()
        require(len(data)==170848+704*i,'transcript size')
        scores=list(struct.unpack_from('<384i',data,4*(12544+3*4608))[2::3])
        winner=scores.index(max(scores))
        require(scores==row['scores'] and (row['step'],row['input'],row['winner'])==(i,seq[i],winner),'score or position')
        state=hashlib.sha256(b'DS-v4'+state+bytes((i,seq[i],winner))+data).digest()
        require(state.hex()==row['state'],'state')
        if i>=38:seq.append(winner)
    require(seq[len(prompt):].decode()==r['out']==' secure ZK solut','output')
    p=median(a['total_ns'] for a in r['runs'])
    print('V4 transcript only',state.hex(),repr(r['out']))
    print('Ratios',p/median(r['baseline_ns']),p/median(json.loads(Path('serial.json').read_text())))
if __name__=='__main__':check()
