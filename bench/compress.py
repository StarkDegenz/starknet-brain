"""Full cleaned stream, single thread, include stream/archive overhead. Verify every inverse."""
import os
import shutil
from pathlib import Path
from protocol import require, sha

TOOL7_SHA='244096cca12b8ec2b1330573071a53550f2369da8f2687af183f41ebdf52a9f5'
LIB7_SHA='35f80d9c8770b11e2f80065a26239bb405fbb9b68b53c795ed9bb8ee53734457'
def tools():
    result={}
    for name in ['gzip','bzip2','xz','zstd']:
        f=shutil.which(name,path='/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin')
        require(f is not None,'Missing '+name)
        result[name]=Path(f).resolve()
    exe=Path(os.environ.get('SEVENZIP','/usr/lib/7zip/7z')).resolve()
    require(exe.is_file(), 'Set SEVENZIP to the pinned Debian 7-Zip binary. See bench/README.md')
    require(sha(exe.read_bytes())==TOOL7_SHA and sha(exe.with_name('7z.so').read_bytes())==LIB7_SHA,
            'Use the pinned 7zip 25.01 binary and module')
    result['7z']=exe
    return result

def sizes(jobs, pages):
    programs=tools()
    work=jobs.base
    data=b''.join(pages)
    src=work/'corpus.bin'
    src.write_bytes(data)
    src.chmod(0o600)
    os.utime(src,(946684800,946684800))
    records={}
    for name,options in [('gzip',['-9','-n']),('bzip2',['-9']),('xz',['-9e','--threads=1']),('zstd',['-19','-T1','-q'])]:
        exe=str(programs[name])
        archive=work/(name+'.stream')
        with archive.open('wb') as out:
            jobs.run(name+' encode',[exe,*options,'-c',src.name],stream=out)
        with archive.open('rb') as f:
            coded=f.read()
        # The paths have their normal extensions for tools checking the suffix.
        dest=work/('corpus.'+{'gzip':'gz','bzip2':'bz2','xz':'xz','zstd':'zst'}[name])
        archive.rename(dest)
        decoded=jobs.run(name+' decode',[exe,'-dc',dest.name])
        require(decoded==data, name+' round trip')
        records[name]=dict(bytes=len(coded),bitsPerByte=round(8*len(coded)/len(data),8),
                           sha256=sha(coded),roundTrip=True,argv=[name,*options,'-c',src.name])
        dest.unlink()
    for order in (16,32):
        label=f'PPMd{order}'
        target=work/(label+'.7z')
        z=str(programs['7z'])
        args=['a','-t7z',f'-m0=PPMd:o={order}:mem=64m','-mmt=1','-mhc=off','-mtm=off','-mta=off','-mtc=off',target.name,src.name]
        jobs.run(label+' encode',[z,*args])
        info=jobs.run(label+' inspect',[z,'l','-slt','-ba',target.name]).decode()
        props=dict(line.split(' = ',1) for line in info.splitlines() if ' = ' in line)
        method=props['Method']
        require(method.lower().startswith(f'ppmd:o{order}:') and int(props['Size'])==len(data),'PPMd order mismatch')
        decoded=jobs.run(label+' decode',[z,'x','-so',target.name])
        require(decoded==data,'PPMd round trip')
        coded=target.read_bytes()
        records[label]=dict(bytes=len(coded),payloadBytes=int(props['Packed Size']),method=method,
                            bitsPerByte=round(8*len(coded)/len(data),8),sha256=sha(coded),roundTrip=True,argv=['7z',*args])
        target.unlink()
    # Explicitly test the four-byte difference from the audit's zstd count.
    zstd=str(programs['zstd'])
    target=work/'diagnostic.zst'
    opt=['-19','-T1','-q','--no-check','-c',src.name]
    with target.open('wb') as out:
        jobs.run('zstd no-check encode',[zstd,*opt],stream=out)
    require(jobs.run('zstd no-check decode',[zstd,'-dc',target.name])==data,'zstd no-check round trip')
    coded=target.read_bytes()
    records['zstdNoCheck']=dict(bytes=len(coded),bitsPerByte=round(8*len(coded)/len(data),8),
                               sha256=sha(coded),roundTrip=True,argv=['zstd',*opt])
    target.unlink()
    src.unlink()
    return records,{name:sha(path.read_bytes()) for name,path in programs.items()}|{'7z.so':LIB7_SHA}
