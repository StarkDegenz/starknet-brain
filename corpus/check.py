"""Re-extract the original PDF and audit content retention without exporting source text."""
import argparse, json, re, subprocess
from collections import Counter
from pathlib import Path
from prepare import sha, convert, PDF, VAL

def require(cond,why):
    if not cond: raise ValueError(why)
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pdf',required=True,type=Path)
    parser.add_argument('--pages',required=True,type=Path)
    args=parser.parse_args()
    audit=json.loads(Path(__file__).with_name('audit.json').read_text())
    require(not VAL and audit['validation_pages']==[] and audit['train']==audit['full'] and audit['val']['tokens']==0,'entire corpus required')
    require(audit['train']['sha256']=='e1b28270e2ab7a8f1ebf50b2413f6d269bdc9db6f60191a2aead67f92c8f0ccd','fixed text fingerprint')
    pdf=args.pdf.read_bytes()
    require(sha(pdf)==PDF==audit['pdf_sha256'],'source hash')
    run=subprocess.run(['pdftotext','-layout','-enc','UTF-8','-','-'],input=pdf,capture_output=True,check=True)
    require(sha(run.stdout)==audit['layout_sha256'],'pdftotext output hash')
    layout=run.stdout.decode().split('\f')
    require(len(layout)==84 and layout[-1]=='','page count')
    warnings=Counter(re.sub(r'^Syntax Error \([0-9]+\): ','',l) for l in run.stderr.decode().splitlines())
    by_split={'train':[], 'val':[], 'full':[]}
    accepted=Counter()
    for i,rec in enumerate(audit['per_page'],1):
        split='val' if i in VAL else 'train'
        require(rec['page']==i and rec['split']==split,'validation split')
        original=layout[i-1]
        footer=re.search(r'\n[ ]*'+str(i)+r'[ \n]*\Z',original)
        require(footer is not None,f'footer {i}')
        content=original[:footer.start()]
        # Independently enumerate permissible deletions of only terminal hyphens.
        choices={m.start(1) for m in re.finditer(r'[A-Za-z](-) *\n *(?=[a-z])',content)}
        revised=(args.pages/f'{i:03}.txt').read_bytes()
        require(sha(revised)==rec['sha256'] and len(revised)==rec['bytes']==rec['tokens'],f'hash on {i}')
        require(revised.endswith(b'\n') and all(b==10 or 32<=b<127 for b in revised),f'encoding on {i}')
        packed=revised.decode('ascii').replace(' ','').replace('\n','')
        cursor=0
        for j,c in enumerate(content):
            if c in (' ','\n'):continue
            equivalent=convert(c).replace(' ','')
            require(equivalent and not equivalent.startswith('<U+'),f'conversion on {i}')
            if j in choices and not packed.startswith('-',cursor):
                accepted['wrapped_hyphens_removed']+=1
                continue
            require(packed.startswith(equivalent,cursor),f'nonspace alignment on {i}')
            cursor+=len(equivalent)
            accepted['mapped_nonspace_input_chars']+=1
        require(cursor==len(packed),f'extra content on {i}')
        accepted['aligned_pages']+=1
        by_split[split].append(revised)
        by_split['full'].append(revised)
    require(accepted['aligned_pages']==83 and accepted['wrapped_hyphens_removed']==120,'alignment totals')
    for split,pages in by_split.items():
        b=b''.join(pages)
        require(sha(b)==audit[split]['sha256'] and len(b)==audit[split]['bytes']==audit[split]['tokens'],split)
    print(json.dumps(dict(status='LOCAL',**accepted,training_pages=len(by_split['train']),
        validation_pages=len(by_split['val']),diagnostics=warnings,
        note='Checks ordered character retention after the same transliteration table. No validation of formula semantics, PDF graphics or reading order.'),indent=2))
if __name__=='__main__':main()
