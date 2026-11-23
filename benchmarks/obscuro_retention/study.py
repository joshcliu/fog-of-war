"""Isolate retained belief width using the already frozen reconstructed engine."""
import argparse
from collections import Counter
import gzip
import json
from pathlib import Path
import random
import shutil
import statistics
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.obscuro_transfer import study as first
from benchmarks.paper_clock import study as shared
from benchmarks.obscuro_factorial.study import audit_roots

WIDTH = {'baseline':262144,'double':524288,'quad':1048576}


def actor(p, arm, seed):
    return [str(ROOT/p['original']),'--mode','reference','--paper-v2','--capacity','4000000',
            '--overflow-sample',str(WIDTH[arm]),'--worlds','256','--seconds','1','--seed',str(seed),
            '--engine',str(ROOT/p['stockfish'])]


def replay_case(p,spec,dest,lane):
    case=p['cases'][spec['index']]
    with gzip.open(ROOT/case['replay'],'rt') as f: game=json.load(f)
    side=case['color'];seat=int(side=='black')
    frames=game['frames']
    include_final=game.get('failedSide')==side
    stream=[side]
    for ply,frame in enumerate(frames if include_final else frames[:-1]):
        stream.append(frame[side])
        if ply%2==seat and ply+1<len(frames):stream.append('move '+frames[ply+1]['move'])
    command=actor(p,spec['panel'],case['seed'])+['--probe','overflow-replay']
    receipt=shared.bounded.run_logged(command,dest/'worker',lane,timeout=1400,input_text='\n'.join(stream)+'\n')
    rows=[json.loads(l) for l in (dest/'worker/stdout.txt').read_text().splitlines()]
    error=(dest/'worker/stderr.txt').read_text()
    if receipt['returncode']:
        assert 'Native belief: empty' in error,error
    with gzip.open(ROOT/case['trace'],'rt') as f: logged=list(map(json.loads,f))
    if spec['panel']=='baseline':
        # Compare the accepted prefix of the original, including pruned layers.
        a=rows[seat::2];accepted=len(frames[1+seat::2])
        assert len(a)>=accepted and len(logged)>=accepted
        assert [(r['positions'],r['overflowUpdates']) for r in a[:accepted]]==[
            (r['positions'],r['overflowUpdates']) for r in logged[:accepted]]
    result=dict(**spec,ok=True,empty=bool(receipt['returncode']),processedObservations=len(rows),
                seconds=receipt['elapsedSeconds'],last=rows[-1] if rows else None)
    shared.save(dest/'score.json',result)
    return result


def game(p,dest):
    import referee
    spec=first.read_json(dest/'spec.json')
    side=spec['color']; slot=ROOT/p['output']/'startup-slots'
    commands={color:actor(p,spec['panel'] if color==side else 'baseline',
                          spec['seed']+(0 if color==side else 1000000))+['--metrics',str(dest/(color+'.jsonl'))]
              for color in ('white','black')}
    shared.save(dest/'receipt.json',dict(spec=spec,commands=commands,binary=p['remoteHashes'][p['original']],clock=[180,2]))
    limit=12 if spec['stage']=='safety' else 800
    events=[]
    wrapper=shared.limited_bot(shared.isolated_bot(referee.Bot,events),slot,4,dest/'startup.jsonl')
    with patch.object(referee,'Bot',wrapper):
        game=referee.run_match(commands['white'],commands['black'],base=180,increment=2,max_plies=limit,
            white_name=spec['panel'] if side=='white' else 'frozen-obscuro',black_name=spec['panel'] if side=='black'
            else 'frozen-obscuro',match_id=spec['id'])
    for key,value in [('replay',game),('isolation',events)]:
        with gzip.open(dest/(key+'.json.gz'),'xt',compresslevel=2) as f: json.dump(value,f)
    reason=game['reason'];result=game['result'];failed=game.get('failedSide')
    points=None if result=='*' else .5 if result=='1/2-1/2' else float((result=='1-0')==(side=='white'))
    row=dict(**spec,points=points,reason=reason,result=result,failedSide=failed,ok=False)
    shared.save(dest/'score.json',row)
    assert points is not None and 'startup' not in reason.lower()
    first.audit_frames(game,limit)
    for color in ('white','black'):
        path=dest/(color+'.jsonl')
        trace=list(map(json.loads,path.read_text().splitlines())) if path.exists() else []
        moves=[f['move'] for f in game['frames'][1+int(color=='black')::2]]
        assert [r['move'] for r in trace[:len(moves)]]==moves
        assert len(trace)==len(moves) or (failed==color and len(trace)==len(moves)+1)
        width=WIDTH[spec['panel']] if color==side else WIDTH['baseline']
        assert all(r['paperV2'] and r['overflowSampleLimit']==width and 0<r['positions']<=4000000 for r in trace)
        audit_roots('256-on',trace)
        if color==side:
            row.update(overflow=max((r['overflowUpdates'] for r in trace),default=0),
                       affectedTurns=sum(r['approximateBelief'] for r in trace),decisions=len(trace),
                       beliefSeconds=sum(r['beliefSeconds'] for r in trace))
        if path.exists():shared.compress(path)
    row['ok']=True
    shared.save(dest/'score.json',row)


def run(path):
    p=first.read_json(path)
    out=ROOT/p['output'];out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/'protocol.json')
    for f,digest in (p['hashes'] | p['remoteHashes']).items():
        assert shared.sha(ROOT/f)==digest,f
    alloc=shared.hardware(p['resources'],p['resources']['maximumWorkers'])
    shared.bounded.LANES=alloc['lanes'];shared.save(out/'allocation.json',alloc)
    slots=out/'startup-slots';slots.mkdir()
    for i in range(4):(slots/str(i)).touch()
    def one(spec,lane):
        dest=out/spec['stage']/spec['id'];dest.mkdir(parents=True,exist_ok=False)
        shared.save(dest/'spec.json',spec)
        if spec['stage']=='replay':return replay_case(p,spec,dest,lane)
        receipt=shared.bounded.run_logged([sys.executable,'-B',__file__,str(path),'--game',str(dest)],
                                         dest/'worker',lane,timeout=5400)
        file=dest/'score.json'
        row=first.read_json(file) if file.exists() else dict(**spec,ok=False,points=None)
        if receipt['returncode']:row['ok']=False
        return row
    def publish(row):
        with (out/'completed.jsonl').open('a') as f:print(json.dumps(row),file=f)
        if not row['ok']: print('Audit failure:',row,flush=True)
    for stage in ('safety','match'):
        start=p['safetySeed'] if stage=='safety' else p['firstSeed']
        count=1 if stage=='safety' else p['pairs']
        specs=[]
        if stage=='match':
            specs=[dict(stage='replay',index=i,panel=arm,id=f"{arm}-{c['id']}") for i,c in enumerate(p['cases']) for arm in WIDTH]
        for seed in range(start,start+count):
            block=[dict(stage=stage,seed=seed,color=color,panel=arm,id=f'{arm}-{seed}-{color}')
                   for arm in WIDTH for color in ('white','black')]
            random.Random(seed+p['orderSeed']).shuffle(block)
            specs.extend(block)
        print(f'Starting {stage}: {count*6} games, {len(specs)-count*6} replays, {len(alloc["lanes"])} allocated lanes',flush=True)
        rows=shared.schedule(specs,alloc['lanes'],one,publish)
        assert len(rows)==len(specs) and all(r['ok'] for r in rows)
        if stage=='safety':
            assert not any(r['failedSide'] for r in rows)
            shared.save(out/'safety.json',rows)
            continue
        groups={}; comp={}
        for arm in WIDTH:
            group=[r for r in rows if r['stage']=='match' and r['panel']==arm]
            assert len({(r['seed'],r['color']) for r in group})==2*count
            for r in group:comp[arm,r['seed'],r['color']]=r['points']
            groups[arm]=dict(**shared.stats(group),outcomes=dict(Counter(r['result'] for r in group)),
                wdl=[sum(r['points']==points for r in group) for points in (1,.5,0)],
                activatedGames=sum(r['overflow']>0 for r in group),candidateForfeits=sum(r['failedSide']==r['color'] for r in group))
        effects={}
        for arm in ('double','quad'):
            diff=[sum(comp[arm,s,c]-comp['baseline',s,c] for c in ('white','black'))/2 for s in range(start,start+count)]
            rng=random.Random(6819)
            samples=sorted(statistics.mean(rng.choices(diff,k=count)) for _ in range(10000))
            effects[arm]=dict(difference=statistics.mean(diff),paired95=[samples[249],samples[9749]])
        shared.save(out/'summary.json',dict(arms=groups,matchedEffects=effects,
                                            replays=[r for r in rows if r['stage']=='replay']))


if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('plan',type=Path)
    ap.add_argument('--game',type=Path)
    args=ap.parse_args()
    if args.game:game(first.read_json(args.plan),args.game)
    else:run(args.plan.resolve())
