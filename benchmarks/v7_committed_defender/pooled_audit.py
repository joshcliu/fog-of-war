"""Measure the error from applying the release commitment rule after averaging hidden histories."""
from collections import defaultdict
import json
import math
from pathlib import Path
import random
from statistics import mean

from benchmarks.v7_target_structure import release_commitment as cal

ROOT=cal.archive.ROOT
SOURCE=ROOT/'results/sketch5-v8-live-reply-forecasts-2026-11-27-v1'
OUT=ROOT/'results/local-v7-pooled-commitment-audit-2026-11-27.json'


def project(p,rate):
    ordered=sorted(p,key=lambda m:(-p[m],m))
    if len(p)<2 or p[ordered[0]]-p[ordered[1]]<=1e-12 or p[ordered[0]]>=1.-1e-12:
        return p.copy()
    result=dict.fromkeys(p,0.)
    for m in ordered[1:3]:
        result[m]=(1.-rate)*p[m]
    result[ordered[0]]=1.-sum(result.values())
    return result


def summarize(rows):
    groups=defaultdict(list)
    for r in rows:
        groups[r['block']].append(r['rawLoss']-r['projectedLoss'])
    diffs=[mean(v) for v in groups.values()]
    rng=random.Random(3498151771)
    boot=sorted(mean(rng.choices(diffs,k=len(diffs))) for _ in range(10000))
    return dict(n=len(rows),blocks=len(diffs),changed=sum(r['changed'] for r in rows),
                rawNLL=mean(r['rawLoss'] for r in rows),projectedNLL=mean(r['projectedLoss'] for r in rows),
                rawBrier=mean(r['rawBrier'] for r in rows),projectedBrier=mean(r['projectedBrier'] for r in rows),
                blockMeanGain=mean(diffs),paired95=[boot[249],boot[9749]])


def run():
    planfile=SOURCE/'protocol.json'
    ledger=SOURCE/'forks-closed.jsonl'
    p=json.loads(planfile.read_bytes())
    assert p['release']==cal.archive.digest(ROOT/'dist/fogitos-v7-tactical32.zip')
    specs={s['index']:s for s in p['origins']}
    inputs=[planfile,ledger,cal.OUT,Path(__file__).resolve()]
    rows=[]
    rate=json.loads(cal.OUT.read_bytes())['hardRate']
    for line in ledger.read_bytes().splitlines():
        r=json.loads(line)['row']
        if r['reason']!='graded' or r['reply']=='END':continue
        file=SOURCE/'forks'/str(r['index'])/'forecast.json'
        inputs.append(file)
        raw=json.loads(file.read_bytes())['models']['full']
        label=r['reply']
        assert abs(sum(raw.values())-1)<1e-6 and abs(raw.get(label,0)-r['scores']['full']['probability'])<1e-6
        projected=project(raw,rate)
        def losses(d):
            prob=d.get(label,0.)
            return -math.log(.98*prob+.02/4209),1.-2*prob+sum(v*v for v in d.values())
        n,b=losses(raw);m,c=losses(projected)
        s=specs[r['index']]
        assert s['side']==r['side'] and s['turn']==r['turn']
        rows.append(dict(index=r['index'],block=s['block'],actingSeat=('white','black')[s['side']],
                         trueReply=label,rawProbability=raw.get(label,0.),projectedProbability=projected.get(label,0.),
                         changed=sum(abs(raw[k]-projected[k]) for k in raw)>2e-8,
                         rawLoss=n,projectedLoss=m,rawBrier=b,projectedBrier=c))
    assert len(rows)==159 and len({r['index'] for r in rows})==159
    cal.archive.write(OUT,dict(all=summarize(rows),byActingSeat={s:summarize([r for r in rows if r['actingSeat']==s])
          for s in ('white','black')},pins={str(f.relative_to(ROOT)):cal.archive.digest(f) for f in inputs},rows=rows,
          meaning='Post-hoc negative control on existing sealed live forecasts. Pool first and then project; this loses uncertainty over distinct defender histories. The new player projects separately at each modeled private information set. This audit grades the actual reply to the move that was played, not alternate choices or points.'))


if __name__=='__main__':
    run()
