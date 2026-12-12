"""Build an instrumented sibling of the submitted engine and launch paired forks."""
import argparse
from collections import Counter
import json
from pathlib import Path
import random
import shutil
import statistics
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.paper_clock import study as shared


def replace_once(path, old, new):
    source=path.read_text()
    if source.count(old)!=1:
        raise ValueError(f'Unexpected frozen source in {path.name}')
    path.write_text(source.replace(old,new))


def build(out):
    native=out/'sources'
    shutil.copytree(ROOT/'native',native)
    belief=native/'belief.cpp'
    marker='int fb_observe(void* p,const char* view,double seconds) {'
    replace_once(belief,marker,'static void (*overflow_boundary)(Pool&,CompatibleSample&,size_t)=nullptr;\n'
                 'static void (*overflow_committed)(Pool&,const std::vector<State>&)=nullptr;\n'+marker)
    marker='for(const auto& state:next)sample.offer(state);'
    replace_once(belief,marker,'if(overflow_boundary)overflow_boundary(pool,sample,next.size());\n                '+marker)
    marker='if(sampling)++pool.overflow_updates;'
    replace_once(belief,marker,'if(sampling && overflow_committed)overflow_committed(pool,committed);\n        '+marker)
    replace_once(native/'runtime.hpp','inline double now() { return std::chrono',
                 'inline double fork_paused_seconds=0.;\ninline double now() { return -fork_paused_seconds + std::chrono')
    cmd=['g++','-std=c++17','-O3','-pthread','-I',str(native),'benchmarks/overflow_fork/host.cpp','-o',str(out/'fork-host')]
    subprocess.run(cmd,check=True)
    return dict(command=cmd,binary=shared.sha(out/'fork-host'),instrumented={f.name:shared.sha(f) for f in (belief,native/'runtime.hpp')})


def summarize(rows):
    pairs=[r for r in rows if r['triggered']]
    differences=[]
    breakdown={}; transitions=Counter()
    for row in pairs:
        small,large=sorted(row['arms'],key=lambda a:a['width'])
        differences.append(large['points']-small['points'])
        transitions[f"{small['points']} to {large['points']}"]+=1
        for arm in (small,large):
            g=breakdown.setdefault(arm['width'],Counter())
            g['points']+=arm['points']
            g['wins']+=arm['points']==1
            g['draws']+=arm['points']==.5
            g['losses']+=arm['points']==0
            if arm['failedSide']==row['checkpoint']['focal']:
                g['focalForfeits']+=1
                g['focalEmpty']+=('belief: empty' in arm['reason'])
                g['focalFlagged']+=arm['reason']=='Time forfeit'
            elif arm['failedSide']:
                g['opponentForfeits']+=1
    interval=None
    if len(pairs)>=2:
        rng=random.Random(182149)
        samples=sorted(sum(rng.choices(differences,k=len(pairs)))/len(pairs) for _ in range(10000))
        interval=[samples[249],samples[9749]]
    return dict(origins=len(rows),forks=len(pairs),nonTriggers=len(rows)-len(pairs),
                untriggeredOutcomes=dict(Counter(r['prefix']['reason'] for r in rows if not r['triggered'])),
                arms=breakdown,pointsDelta=sum(differences),meanPairedGain=statistics.mean(differences) if pairs else None,
                paired95=interval,transitions=transitions,
                samplesVerified=sum(all(a['firstSampleDigest'] for a in r['arms']) for r in pairs))


def main(path):
    p=json.loads(path.read_text())
    out=ROOT/p['output'];out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/'protocol.json')
    for f,expected in (p['hashes']|p['remoteHashes']).items():
        if shared.sha(ROOT/f)!=expected: raise ValueError('Pinned input mismatch: '+f)
    shared.save(out/'build.json',build(out))
    alloc=shared.hardware(p['resources'],p['resources']['maximumWorkers'])
    shared.bounded.LANES=alloc['lanes'];shared.save(out/'allocation.json',alloc)
    def one(spec,lane):
        dest=out/spec['stage']/str(spec['seed']);dest.mkdir(parents=True,exist_ok=False)
        shared.save(dest/'spec.json',spec)
        receipt=shared.bounded.run_logged([sys.executable,'-Bu','benchmarks/overflow_fork/family.py',path,dest/'spec.json'],
                                         dest/'worker',lane,timeout=5400)
        if receipt['returncode']:
            return dict(ok=False,**spec,error=(dest/'worker/stderr.txt').read_text()[-1800:])
        return json.loads((dest/'score.json').read_text())
    def publish(row):
        with (out/'completed.jsonl').open('a') as f: print(json.dumps(row),file=f)
        print(row.get('stage'),row.get('seed'), 'fork' if row.get('triggered') else 'closed',
              row.get('error',''),flush=True)
    controls=[dict(stage='parity',seed=p['safetySeed'],cap=4000000,small=262144,large=524288,rounds=4,roots=32,limit=8)]
    for i,(small,large) in enumerate([(16,16),(16,32)]):
        controls.append(dict(stage='safety',seed=p['safetySeed']+1+i,cap=64,small=small,large=large,
                             rounds=4,roots=32,limit=32,after=4))
    rows=shared.schedule(controls,alloc['lanes'],one,publish)
    assert len(rows)==len(controls) and all(r['ok'] for r in rows),rows
    shared.save(out/'preflight.json',rows)
    origins=[dict(stage='origins',seed=s,cap=4000000,small=262144,large=524288,rounds=0,roots=256,limit=800)
             for s in range(p['firstSeed'],p['firstSeed']+p['origins'])]
    print('Preflight passed. Starting',len(origins),'fresh origins on',len(alloc['lanes']),'CPU lanes.',flush=True)
    rows=shared.schedule(origins,alloc['lanes'],one,publish)
    assert len(rows)==len(origins) and all(r['ok'] for r in rows), 'Inspect failed origin; preserve partials.'
    shared.save(out/'summary.json',summarize(rows))


if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True)
    main(ap.parse_args().plan.resolve())
