"""Lossless completed-worker compression with readback before raw removal."""
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil

def sha(path,compressed=False):
    h=hashlib.sha256();opener=gzip.open if compressed else open
    with opener(path,'rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()

def read(path):
    path=Path(path)
    if path.exists():return json.loads(path.read_text())
    with gzip.open(str(path)+'.gz','rt') as f:return json.load(f)

def compact(folder):
    folder=Path(folder);records=[]
    # Parent and checkpoint files remain addressable by the unchanged actors.
    candidates=[p for p in folder.rglob('*') if p.is_file() and p.suffix in ('.json','.jsonl')
                and p.name not in ('parent.json','state.json') and p.stat().st_size>=65536]
    with (folder/'compression-journal.jsonl').open('x') as journal:
        for path in sorted(candidates):
            target=Path(str(path)+'.gz');before=sha(path);size=path.stat().st_size
            with path.open('rb') as source,target.open('xb') as target_file:
                with gzip.GzipFile(filename='',mode='wb',fileobj=target_file,compresslevel=1,mtime=0) as f:
                    shutil.copyfileobj(source,f,1024*1024)
            assert sha(target,True)==before and sha(path)==before
            record=dict(path=str(path.relative_to(folder)),sha256=before,bytes=size,
                stored=str(target.relative_to(folder)),storedSha256=sha(target),storedBytes=target.stat().st_size)
            journal.write(json.dumps(record)+'\n');journal.flush();os.fsync(journal.fileno())
            path.unlink();records.append(record)
    result=dict(passed=True,files=records,rawBytes=sum(r['bytes'] for r in records),storedBytes=sum(r['storedBytes'] for r in records))
    with (folder/'compression.json').open('x') as f:json.dump(result,f)
    return dict(files=len(records),rawBytes=result['rawBytes'],storedBytes=result['storedBytes'],verifiedReadback=True)

def contracts(folder):
    folder=Path(folder);folder.mkdir(exist_ok=False)
    value={'rows':['abcde'*200]*150};path=folder/'result.json';path.write_text(json.dumps(value))
    protected=folder/'parent.json';protected.write_text(json.dumps(value))
    summary=compact(folder)
    assert summary['files']==1 and not path.exists() and protected.exists()
    assert read(path)==value and read(protected)==value
    record=read(folder/'compression.json')['files'][0]
    assert sha(folder/record['stored'],True)==record['sha256']
    assert summary['storedBytes']<summary['rawBytes']
    return dict(passed=True,roundTrip=True,privateCheckpointsProtected=True,**summary)
