"""Phase A. Rebuild the complete empirical, codec and v2 benchmark in one command."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
import argparse
import json
import os
import tempfile
from compress import sizes
from protocol import (ROOT,PAPER,CORPUS,WEIGHTS,LENGTH,ENGLISH,PINS,NAMES,require,
                      read_pages,verify_pins,readjson,cases,loop)
from runner import limits, Jobs

def dump(p,obj):
    content=json.dumps(obj,indent=2,ensure_ascii=True,allow_nan=False)+'\n'
    p.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.NamedTemporaryFile('w',dir=p.parent,delete=False) as out:
        out.write(content)
    Path(out.name).replace(p)

def reconstruct(jobs, pdf):
    work=jobs.base
    pages=work/'pages'
    args=[sys.executable,'-I','-B',ROOT/'corpus/prepare.py','--pdf',pdf,'--out',pages,'--audit',work/'audit.json']
    jobs.run('extract PDF with v2 pipeline',args)
    require((work/'audit.json').read_bytes()==(ROOT/'corpus/audit.json').read_bytes(),'v2 extraction audit drift')
    # check.py imports prepare from the immediately adjacent pinned file.
    report=jobs.run('audit normalized pages',[sys.executable,'-B',ROOT/'corpus/check.py','--pdf',pdf,'--pages',pages])
    require(json.loads(report)==readjson(ROOT/'corpus/retention.json'),'retention audit')
    return pages

def run(folder,jobs):
    pages=read_pages(folder)
    groups=cases(pages)
    codecs,exe=sizes(jobs,pages)
    bench=ROOT/'bench'
    controls=int(jobs.run('synthetic backoff controls',[sys.executable,'-I','-B',bench/'sanity.py']))
    results=dict(status='LOCAL',scope='In-sample, v2-normalized ASCII, all predictors greedy. No held-out split.',
                 pdfSha256=PAPER,corpusSha256=CORPUS,corpusBytes=sum(map(len,pages)),pages=len(pages),
                 openingSha256=PINS['results/openings.json'],v2WeightsSha256=WEIGHTS,
                 releaseBytes=(ROOT/'reference/v2/model/weights.bin').stat().st_size,
                 generatedBytes=LENGTH,toolSha256=exe,compression=codecs,englishPrompts=ENGLISH,
                 checks=dict(syntheticGenerations=controls),cases={},predictors={})
    for key,group in groups.items():
        results['cases'][key]=dict(n=len(group),referenceLoops=sum(loop(r) for _,r,_ in group),
                                    positions=[marks for _,_,marks in group])
    for name in NAMES:
        row=json.loads(jobs.run('predict '+name,[sys.executable,'-I','-B',bench/'score.py',folder,name]))
        results['predictors'][name]=row
        print('LOCAL',name,'at least 100 at lengths 16, 30, flip and stress:',
              [row['suites'][n]['ge100'] for n in ('16','30','flip','stress')],flush=True)
    results['table']=[]
    for name,p in results['predictors'].items():
        m=p['suites']
        results['table'].append(dict(status='LOCAL',predictor=name,contextCap=int(name[1:]) if name.startswith('k') else (256 if name=='v2' else None),
           ge100={k:v['ge100'] for k,v in m.items()},denominators={k:v['n'] for k,v in m.items()},
           mean30=m['30']['mean'],median30=m['30']['median'],maximum30=m['30']['maximum'],
           full160at30=m['30']['full160'],loops30=m['30']['loops'],english={k:v for k,v in p['english'].items() if k!='rows'}))
    draft=jobs.base/'compare.json'
    dump(draft,results)
    results['checks']['suffixArrayOracle']=json.loads(jobs.run('independent suffix-array replay',
               [sys.executable,'-I','-B',bench/'independent.py',folder,draft]))
    results['checks']['v2ArchivedOutputDigests']=sum(len(groups[k]) for k in ('8','16','24','29','30','stress'))
    return results

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    source=parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--pages',type=Path,help='private folder containing 001.txt through 083.txt')
    source.add_argument('--pdf',type=Path,help='local pinned PDF, private temporary extraction')
    parser.add_argument('--out',type=Path,required=True)
    args=parser.parse_args()
    require(os.geteuid()!=0,'run as an unprivileged user')
    require(sys.version_info[:2]==(3,12),'use Python 3.12')
    limits()
    verify_pins()
    with tempfile.TemporaryDirectory(prefix='brain-phaseA-') as td:
        jobs=Jobs(Path(td).resolve())
        folder=args.pages.resolve() if args.pages else reconstruct(jobs,args.pdf.resolve())
        result=run(folder,jobs)
        output=args.out.resolve()
        require(output.suffix=='.json','choose a JSON output')
        require(output not in [(ROOT/f).resolve() for f in PINS],'output would overwrite reference data')
        dump(output,result)
        timing=jobs.report()
        dump(output.with_suffix('.resources.json'),timing)
        print('LOCAL elapsed seconds',timing['wallSeconds'],'largest process peak KiB',timing['largestProcessPeakRSSKiB'])
        print('PASS all benchmark checks')
if __name__=='__main__':
    main()
