import sys,json,zipfile,re,hashlib
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor

counts=dict(network4=8500,blind2=800,flow2=4096,roles2=4608,scale=12288)
def pack(name):
    raw,aux,dest=map(Path,sys.argv[1:])
    dest.mkdir(exist_ok=True)
    target=dest/f'r10-{name}.zip'
    with zipfile.ZipFile(target,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=3) as z:
        if name=='cpu':
            for file in ['opt.csv','factor.csv']:
                data=(aux/file).read_bytes()
                assert re.fullmatch(rb'[-0-9,\r\n]+',data)
                z.writestr('cpu/'+file,data)
        else:
            keys={'id','n','rows'}
            if name=='blind2':keys.add('map')
            elif name!='network4':keys.update(['x','h'])
            for i in range(counts[name]):
                file=f'{name}/{i}.json'
                data=(raw/file).read_bytes()
                assert not re.search(rb'[^-0-9,\s\[\]{}:"]',re.sub(rb'"(?:id|n|rows|map|x|h)"',b'',data))
                obj=json.loads(data)
                assert obj['id']==i and set(obj)==keys
                z.writestr('results/'+file,data)
    with target.open('rb') as f:
        return target.name,[target.stat().st_size,hashlib.file_digest(f,'sha256').hexdigest()]
if __name__=='__main__':
    with ProcessPoolExecutor(6) as pool:
        Path('volumes.json').write_text(json.dumps(dict(pool.map(pack,[*counts,'cpu'])),indent=2)+'\n')
