"""Audited one-move comparison of the solver choice with the released correction."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import subprocess
import sys
import tarfile


def main(program, telemetry, archives):
    metrics={}; all_origins={}; inputs=[]; lengths={}; losses={}; missing=[]; exposures=Counter()
    with gzip.open(telemetry,'rt') as f:
        for line in f:
            key,n,rows=json.loads(line)
            if key in metrics:raise ValueError(key)
            metrics[key]=(n,rows)
    for path in archives:
        with tarfile.open(path) as t:
            for m in t:
                if not m.isfile() or not m.name.endswith('.json.gz'):continue
                parts=Path(m.name).parts
                group=parts[0] if len(parts)>1 else 'attack-confirm-v10'
                if group.startswith('v11rc1-'):continue
                slot=parts[-1].split('.')[0]; key=group+'/'+slot
                if key not in metrics:missing.append([key,'no telemetry']);continue
                if key in lengths: raise ValueError(key)
                n,data=metrics[key]
                game=json.loads(gzip.decompress(t.extractfile(m).read()))
                frames=game['frames']
                black=slot.endswith('-black')
                lengths[key]=len(frames)-1
                lost=game['reason']=='King capturable' and game['result']==('1-0' if black else '0-1')
                losses[key]=lost
                turns={2*(v['seq']-1)+int(black):v for v in data}
                if any(p<0 or p+1>=len(frames) or frames[p+1]['move']!=row['move'] or not row['kingSearchedMove']
                       for p,row in turns.items()):
                    missing.append([key,'override action or turn mismatch']); continue
                exposures[group]+=1
                if not turns:continue
                inputs.append('GAME '+key)
                for ply,(a,b) in enumerate(zip(frames,frames[1:])):
                    alt='-'
                    if ply in turns:
                        row=turns[ply]; alt=row['kingSearchedMove']
                        all_origins[key,ply]=row
                    inputs.append(' '.join((b['move'],a['white'],a['black'],alt)))
    proc=subprocess.run([program],input='\n'.join(inputs)+'\n',text=True,capture_output=True,check=True)
    hits=set(); scores=defaultdict(lambda:defaultdict(Counter)); examples=defaultdict(list)
    for line in proc.stdout.splitlines():
        key,step,x,y=line.split(); ply=int(step);old=int(x);new=int(y)
        if (key,ply) in hits:raise ValueError('duplicate')
        hits.add((key,ply))
        if bool(new)!=bool(losses[key] and ply+1==lengths[key]):
            raise ValueError((key,ply,'played loss conflicts with referee'))
        r=all_origins[key,ply];group=key.split('/')[0]
        subsets=['all']
        if r['positions']<=32 and r['kingScanned']==r['positions']:subsets.append('completeSmall')
        if r['kingRiskBestWhole']>r['kingRiskWhole']+1e-10:subsets.append('riskRises')
        for subset in subsets:
            cat='bothLose' if old and new else 'removedImmediateLoss' if old else 'introducedImmediateLoss' if new else 'bothSurvive'
            scores[group][subset][cat]+=1
        if old!=new:
            examples[group].append(dict(game=key,ply=ply,original=r['kingSearchedMove'],final=r['move'],boards=r['positions'],
                originalLost=old,playedLost=new,riskBefore=r['kingRiskWhole'],riskAfter=r['kingRiskBestWhole']))
    if hits!=set(all_origins):raise ValueError('Incomplete grading')
    print(json.dumps(dict(games=exposures,missing=missing,categories=scores,examples=examples),indent=2))


if __name__=='__main__':
    main(*map(Path,sys.argv[1:3]),list(map(Path,sys.argv[3:])))
