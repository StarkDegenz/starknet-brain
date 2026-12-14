"""Reconstruct local-only ASCII pages for the fixed 2018 PDF. Never publish page files by default."""
import argparse, hashlib, json, re, subprocess
from pathlib import Path
from collections import Counter
URL='https://starkware.co/wp-content/uploads/2022/05/STARK-paper.pdf'
PDF='53c5ceb3b255baa76bde411827769684c9d2aa8a4a8f68c31acb3c0311b1c821'
VAL=frozenset()  # Tier 0 v2 uses the entire paper as training data.
def sha(b):return hashlib.sha256(b).hexdigest()
M=dict(zip('“”‘’–—−·•×÷∗◦ıµ™†ˆ˜', ['"','"',"'","'",'-','--','-','*','*','*','/','*','o','i','mu','(TM)','+','^','~'], strict=True))
M.update(dict(zip('∈≤→⊂≥←≈∧∪∀⊆∆√∃⊕↔Ω⇒⇐∩∼∞∅', [' in ','<=','->',' subset ','>=','<-','~=',' and ',' union ',' forall ',' subseteq ','Delta','sqrt',' exists ',' xor ','<->','Omega','=>','<=',' intersect ','~','inf','emptyset'],strict=True)))
M.update(dict(zip('τρδΦφαζλπχηκθΘβξψγωΣ','tau rho delta Phi phi alpha zeta lambda pi chi eta kappa theta Theta beta xi psi gamma omega Sigma'.split(),strict=True)))
M.update(dict(zip('\u0304\u0302\u0308\u0301\u0303\u030c', ['_bar','_hat','"',"'",'~','_check'],strict=True)))
M.update({chr(i):a for i,a in {1:')',2:'[',3:']',8:'{',15:'epsilon',16:'(',17:')',18:'(',19:')',20:'[',21:']',26:'{',27:'}',28:'<<',29:'>>'}.items()})
M.update({chr(0xf800+i):a for i,a in zip([*range(0xeb,0xf5),*range(0xf6,0xff)],'(|)[|]{{{|)|)[|]}}}',strict=True)})
def convert(c):
    if 32<=ord(c)<127 or c=='\n':return c
    return M.get(c,'<U+%04X>'%ord(c))
def clean(p,n,totals):
    # Split only on LF. Python splitlines also splits on some mathematical character codes.
    lines=p.strip(' \n').split('\n')
    if lines[-1].strip(' ')!=str(n):raise ValueError('footer mismatch on page %d'%n)
    body='\n'.join(lines[:-1])
    totals['footer']+=1
    def repair(m):
        a,b=m.groups()
        keep=a.lower() in {'be','proof','to','collision','non','reed','instance','witness'}
        totals['retained_hyphen' if keep else 'soft_hyphen']+=1
        return a+('-' if keep else '')+b
    body=re.sub(r'([A-Za-z]+)- *\n *([a-z]+)',repair,body)
    body=''.join(map(convert,body))
    out=[]
    for raw in body.split('\n'):
        s=re.sub(' +',' ',raw.strip(' '))
        if not s:
            if out and out[-1]:out.append('')
            continue
        # Unwrap long running prose, retaining breaks around displays, headings, lists and short rows.
        if (out and len(out[-1])>=65 and len(s)>7 and
            re.search('[a-zA-Z]{3}',s) and re.search('[a-zA-Z]{4}',out[-1]) and
            not re.match(r'^(?:\* |\[\d+\]|\d+\.|[A-Z]\.\d)',s) and
            out[-1].count(' . ')<3 and s.count(' . ')<3 and raw.count('    ')<3):
            out[-1]+=' '+s
        else:out.append(s)
    b=('\n'.join(out).strip()+'\n').encode('ascii')
    if not b.strip() or any(c!=10 and not 32<=c<127 for c in b):raise ValueError('page encoding')
    return b
def main():
    a=argparse.ArgumentParser(description=__doc__)
    a.add_argument('--pdf',required=True,type=Path)
    a.add_argument('--out',required=True,type=Path)
    a.add_argument('--audit',type=Path,default=Path(__file__).with_name('audit.json'))
    opt=a.parse_args()
    b=opt.pdf.read_bytes()
    if sha(b)!=PDF or len(b)!=819661:raise ValueError('PDF fingerprint mismatch')
    proc=subprocess.run(['pdftotext','-layout','-enc','UTF-8','-','-'],input=b,capture_output=True,check=True)
    pages=proc.stdout.decode('utf-8').split('\f')
    if pages.pop()!='' or len(pages)!=83:raise ValueError('expected 83 pages')
    totals=Counter()
    result={i:clean(p,i,totals) for i,p in enumerate(pages,1)}
    opt.out.mkdir(exist_ok=True,parents=True,mode=0o700)
    for i,buf in result.items():
        f=opt.out/f'{i:03}.txt'
        f.write_bytes(buf)
        f.chmod(0o600)
    def report(b):return dict(bytes=len(b),tokens=len(b),sha256=sha(b))
    audit=dict(status='LOCAL',source=URL,pdf_sha256=PDF,pdf_bytes=len(b),pages=83,validation_pages=sorted(VAL),
        extractor=subprocess.run(['pdftotext','-v'],capture_output=True).stderr.decode().splitlines()[0],
        layout_bytes=len(proc.stdout),layout_sha256=sha(proc.stdout),diagnostics=len(proc.stderr.splitlines()),
        fixes=dict(totals),unknown_glyphs=sorted({convert(c) for c in ''.join(pages) if convert(c).startswith('<U+')}),
        full=report(b''.join(result.values())),
        train=report(b''.join(x for i,x in result.items() if i not in VAL)),
        val=report(b''.join(x for i,x in result.items() if i in VAL)),
        per_page=[dict(page=i,split='val' if i in VAL else 'train',**report(x)) for i,x in result.items()])
    opt.audit.write_text(json.dumps(audit,indent=2)+'\n')
    print(json.dumps({k:v for k,v in audit.items() if k!='per_page'},indent=2))
if __name__=='__main__':main()
