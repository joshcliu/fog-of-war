"""Copy exact closed-corpus files for all repeats of the three fixed examples."""
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import shlex
import subprocess
import tarfile

ROOT=Path(__file__).resolve().parents[1]
READER=r'''
from contextlib import ExitStack
import fcntl,hashlib,io,json,pathlib,sys,tarfile
root=pathlib.Path(sys.argv[1]);request=json.load(sys.stdin)
base=root/'results/sketch5-paired-advantage-corpus-2026-11-12-v1'
assert not json.loads((base/'terminal.json').read_text())['failed']
with ExitStack()as stack:
    for name in ('.source-slot.lock','.compute-slot.lock'):
        f=stack.enter_context((root/'results'/name).open('rb'))
        fcntl.flock(f,fcntl.LOCK_SH|fcntl.LOCK_NB)
    archive=io.BytesIO()
    with tarfile.open(fileobj=archive,mode='w:gz')as tar:
        for name,h in request.items():
            p=root/name;assert p.is_relative_to(base) and p.is_file() and not p.is_symlink()
            content=p.read_bytes();assert hashlib.sha256(content).hexdigest()==h,name
            info=tarfile.TarInfo(name);info.size=len(content);tar.addfile(info,io.BytesIO(content))
    sys.stdout.buffer.write(archive.getvalue())
'''


def main():
    source=ROOT/'results/paired-advantage-closed-review-2026-11-12-v2.json'
    review=json.loads(source.read_text());assert review['passed']
    receipt_path=ROOT/'results/paired-advantage-corpus-closed-2026-11-12-v1.json'
    receipt=json.loads(receipt_path.read_text());base='results/sketch5-paired-advantage-corpus-2026-11-12-v1'
    request={};ids=sorted({r['sourceIndex'] for r in review['examples']})
    def add(name):
        if name not in receipt['files']:name+='.gz'
        assert name in receipt['files'],name
        request[name]=receipt['files'][name]
    for i in ids:
        for name in ('parent.json','features.json'):
            add(f'{base}/parent-{i:02d}/{name}')
        for j in range(16):
            for a in (0,1):
                folder=f'{base}/rollout-{i:02d}-{j}-{a}'
                for name in ('frames.jsonl','result.json','white/decision-details.jsonl','black/decision-details.jsonl'):
                    # An immediately terminal branch has no controller decisions.
                    if name.endswith('decision-details.jsonl') and not any(folder+'/'+name+s in receipt['files'] for s in ('','.gz')):
                        continue
                    add(folder+'/'+name)
    out=ROOT/'results/paired-advantage-gameplay-snapshot-2026-11-12-v1'
    assert not out.exists()
    cfg=json.loads((ROOT/'.remote-compute.json').read_text());assert Path(cfg['controlSocket']).exists()
    ssh=['ssh','-F',cfg['sshConfig'],'-S',cfg['controlSocket'],'-o','BatchMode=yes','-o','ProxyCommand=false']
    subprocess.run([*ssh,'-O','check',cfg['host']],check=True,timeout=10)
    result=subprocess.run([*ssh,cfg['host'],shlex.join(['python3','-c',READER,cfg['root']])],
        input=json.dumps(request).encode(),capture_output=True,timeout=120,check=True)
    out.mkdir()
    with tarfile.open(fileobj=io.BytesIO(result.stdout),mode='r:gz')as tar:
        members=tar.getmembers();assert {m.name for m in members}==set(request) and len(members)==len(request)
        for member in members:
            assert member.isfile() and member.name in request
            p=out/member.name;assert p.resolve().is_relative_to(out.resolve())
            content=tar.extractfile(member).read();assert hashlib.sha256(content).hexdigest()==request[member.name]
            p.parent.mkdir(parents=True,exist_ok=True)
            with p.open('xb')as f:f.write(content)
    manifest=dict(checkedAt=datetime.now(timezone.utc).isoformat(),posthocSelected=True,
        sourceReviewSha256=hashlib.sha256(source.read_bytes()).hexdigest(),
        closedReceiptSha256=hashlib.sha256(receipt_path.read_bytes()).hexdigest(),
        sourceIndices=ids,allSixteenRepeatsAndBothActions=True,files=request,readOnly=True)
    with (out/'manifest.json').open('x')as f:json.dump(manifest,f,indent=2);f.write('\n')
    print(json.dumps(dict(output=str(out.relative_to(ROOT)),files=len(request),compressedBytes=len(result.stdout),sourceIndices=ids)))


if __name__=='__main__':main()
