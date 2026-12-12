"""Register the exact leaf shortcut only after complete numerical and conditional-policy parity."""
from datetime import datetime, timezone
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.strategic_options.fast import HERE,compile_fast,qualify
from benchmarks.strategic_options.register import ID,write_new
from benchmarks.submission_composition.study import read,sha


def main():
    prev=ROOT/'benchmarks/plans'/(ID+'-package2.json')
    p=read(prev)
    design=read(HERE/'fast-register-design.json')
    out=ROOT/'results/local-strategic-options-fast-2026-11-17-v1'
    out.mkdir(exist_ok=False)
    designfile=out/'protocol.json';write_new(designfile,design)
    old=ROOT/'results/local-strategic-options-2026-11-17-v1'
    f=read(old/'package-fixture.json')
    keep={(x['game'],x['ply']) for x in read(old/'review.json')['selected']}
    files=[]
    for name,digest in read(old/'sealed.json').items():
        assert sha(old/name)==digest
        g=read(old/name);s=g['selected']
        if not s or (g['game'],s['ply']) not in keep:continue
        import json
        with (ROOT/g['game']/'candidate.jsonl').open() as trace:
            row=next(r for r in map(json.loads,trace) if r['ply']==s['ply'])
        dest=out/name
        write_new(dest,dict(view=s['privateView'],chosen=s['info']['move'],row={k:row[k] for k in f['row']}))
        files.append(str(dest.relative_to(ROOT)))
    assert len(files)==11
    p['fixtures']=files
    fast=compile_fast(['c++','-O3','-std=c++17','-shared','-fPIC'],out)
    r=qualify(p,out,old/'options.so',fast)
    print({k:r[k] for k in ('passed','oldMedian','fastMedian','conditionalBranches','pairedMedianTimeRatio')},flush=True)
    if not r['passed']:return
    p.update(id=design['id'],output='results/'+design['id'],registeredAt=datetime.now(timezone.utc).isoformat(),
             runner='benchmarks/strategic_options/fast_games.py',engineeringGate=design,
             referencePackage=str(Path(read(prev)['output'])/'option/package'),wireSeed=844137601)
    del p['expectedPackageManifest']
    for g in p['games']:
        before=g['seed']
        g['seed']+=10000
        g['id']=g['id'].replace(str(before),str(g['seed']))
    seeds={g['seed'] for g in p['games']}
    for pl in (ROOT/'benchmarks/plans').glob('*.json'):
        if '844137' in pl.read_text():
            existing=read(pl)
            if isinstance(existing,dict):
                assert not any(isinstance(g,dict) and g.get('seed') in seeds for g in existing.get('games',[]))
    for file in [prev,designfile,*[ROOT/f for f in files],out/'fast-qualification.json',
                 *(HERE/f for f in ('fast.py','fast_games.py','fast_register.py','fast_leaf.hpp','fast-register-design.json'))]:
        p['hashes'][str(file.relative_to(ROOT))]=sha(file)
    write_new(ROOT/'benchmarks/plans'/(p['id']+'.json'),p)


if __name__=='__main__':
    with compute_slot('qualify and register the faster strategic options player'):
        main()
