"""Play submitted v5 and its immutable reliability checkpoint against three historical bots."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import random
import shutil
from statistics import fmean
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import referee
from benchmarks.misty_validation.contracts import command_for
from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.paper_clock import study as shared
from benchmarks.v5_deadline_reserve.ablation import command as parent_command
from benchmarks.v5_deadline_reserve.study import read,write_gz

SIDES=('white','black')
ARMS=('reserve','frozen')
OPPONENTS=('adaptive','auxiliary','arena-v4')


def command(plan,label,seed,log):
    if label in ARMS:
        return parent_command(plan,label,seed,log)
    if label=='arena-v4':
        return [str(ROOT/plan['python']),'-I','-S','-B',str(ROOT/plan['output']/'arena-v4/launch.py'),
                '--seed',str(seed),'--metrics',str(log)]
    return command_for(ROOT,plan['opponents'][label],{},seed,log)


def play(plan,d):
    spec=read(d/'spec.json');seat=SIDES.index(spec['color'])
    names=[spec['opponent']]*2;names[seat]=spec['arm']
    commands=[command(plan,name,spec['seed']+(i!=seat)*1000000,d/(SIDES[i]+'.jsonl')) for i,name in enumerate(names)]
    shared.save(d/'receipt.json',dict(roles=names,commands=commands,clock=[180,2]))
    events=[]
    bot=shared.limited_bot(shared.isolated_bot(referee.Bot,events),ROOT/plan['output']/'slots',6,d/'startup.jsonl')
    limit=12 if spec['stage']=='safety' else 10000
    with patch.object(referee,'Bot',bot):
        g=referee.run_match(*commands,match_id=spec['id'],white_name=names[0],black_name=names[1],max_plies=limit)
    write_gz(d/'replay.json.gz',g)
    write_gz(d/'isolation.json.gz',events)
    audit_frames(g,limit)
    assert 'startup' not in g['reason'].lower()
    tally=Counter()
    for i,color in enumerate(SIDES):
        f=d/(color+'.jsonl')
        rows=list(map(json.loads,f.read_text().splitlines())) if f.exists() else []
        actions=[r['move'] for r in g['frames'][1+i::2]]
        n=min(len(actions),len(rows))
        assert [r['move'] for r in rows[:n]]==actions[:n]
        assert len(actions)-1<=len(rows)<=len(actions)+int(g.get('failedSide')==color)
        if seat==i:tally.update(r.get('decisionSource','native') for r in rows[:n])
        if f.exists():shared.compress(f)
    points=.5 if g['result']=='1/2-1/2' else float((g['result']=='1-0')==(seat==0))
    shared.save(d/'score.json',dict(**spec,ok=True,points=points,failedSide=g.get('failedSide'),reason=g['reason'],
        actions=len(g['frames'])-1,candidateSources=tally))


def summarize(rows):
    panels={}
    families=defaultdict(list)
    for op in OPPONENTS:
        cell={a:[r for r in rows if r['opponent']==op and r['arm']==a] for a in ARMS}
        seeds={r['seed'] for r in cell['reserve']}
        assert len(seeds)==12
        for matches in cell.values():
            assert len(matches)==24 and {(r['seed'],r['color']) for r in matches}=={(s,c) for s in seeds for c in SIDES}
        delta=[]
        for s in sorted(seeds):
            term=sum(r['points'] for r in cell['reserve'] if r['seed']==s)-sum(r['points'] for r in cell['frozen'] if r['seed']==s)
            families[s].append(term/2);delta.append(term/2)
        def interval(values):
            rng=random.Random(8196005)
            boot=sorted(fmean(rng.choices(values,k=len(values))) for _ in range(4000))
            return [boot[99],boot[3899]]
        byarm={}
        for a,games in cell.items():
            on_board=[r for r in games if not r['failedSide']]
            byarm[a]=dict(**shared.stats(games),onBoardGames=len(on_board),
                onBoardPoints=sum(r['points'] for r in on_board),wdl=[sum(r['points']==v for r in games) for v in (1,.5,0)],
                ownForfeits=sum(r['failedSide']==r['color'] for r in games),opponentForfeits=sum(bool(r['failedSide']) and r['failedSide']!=r['color'] for r in games))
        panels[op]=dict(arms=byarm,scoreDifference=fmean(delta),paired95=interval(delta))
    assert len(families)==12 and all(len(v)==3 for v in families.values())
    diffs=[fmean(v) for v in families.values()]
    gain=fmean(diffs);ci=interval(diffs)
    eligible=ci[0]>0 and all(p['scoreDifference']>=-2/24 and p['arms']['reserve']['ownForfeits']==0 for p in panels.values())
    return dict(panels=panels,matchedMeanDifference=gain,paired95=ci,qualifiesForReplication=eligible)


def main(path):
    plan=read(path);out=ROOT/plan['output'];out.mkdir(exist_ok=False);shutil.copyfile(path,out/'protocol.json')
    for f,digest in (plan['hashes']|plan['remoteHashes']).items():assert shared.sha(ROOT/f)==digest,f
    shared.unpack(ROOT/plan['arenaV4'],out/'arena-v4',plan['remoteHashes'][plan['arenaV4']])
    for label in ('adaptive','auxiliary'):
        # Historical native executables resolve Stockfish adjacent to themselves.
        engine=(ROOT/plan['opponents'][label]['binary']).with_name('stockfish14')
        assert shared.sha(engine)==plan['remoteHashes'][plan['stockfish']]
    allocation=shared.hardware(plan['resources'],plan['resources']['maximumWorkers'])
    shared.bounded.LANES=allocation['lanes'];shared.save(out/'allocation.json',allocation)
    (out/'slots').mkdir()
    for i in range(6):(out/'slots'/str(i)).touch()
    def worker(group,lane):
        result=[]
        for spec in group['games']:
            dest=out/spec['stage']/spec['id'];dest.mkdir(parents=True,exist_ok=False);shared.save(dest/'spec.json',spec)
            rec=shared.bounded.run_logged([sys.executable,'-Bu',__file__,path,dest],dest/'worker',lane,timeout=2400)
            if rec['returncode']:raise RuntimeError((dest/'worker/stderr.txt').read_text()[-1200:])
            result.append(read(dest/'score.json'))
        return dict(ok=True,id=group['id'],games=result)
    def publish(pair):
        with (out/'completed-pairs.jsonl').open('a') as dest:print(json.dumps(pair),file=dest)
        print(pair.get('id'),pair.get('error',''),flush=True)
    for stage in ('safety','match'):
        first=plan['safetySeed'] if stage=='safety' else plan['firstSeed']
        groups=[]
        for op in OPPONENTS:
            for seed in range(first,first+(1 if stage=='safety' else 12)):
                for color in SIDES:
                    group=f'{op}-{seed}-{color}';arms=list(ARMS);random.Random(group).shuffle(arms)
                    games=[dict(id=f'{group}-{arm}',stage=stage,opponent=op,seed=seed,color=color,arm=arm) for arm in arms]
                    groups.append(dict(id=group,games=games))
        random.Random(first).shuffle(groups)
        pairs=shared.schedule(groups,allocation['lanes'],worker,publish)
        assert len(pairs)==len(groups) and all(x.get('ok') for x in pairs)
        rows=[r for x in pairs for r in x['games']]
        if stage=='safety':assert len(rows)==12 and not any(r['failedSide'] for r in rows)
        else:shared.save(out/'summary.json',summarize(rows))


if __name__=='__main__':
    path=Path(sys.argv[1]).resolve()
    if len(sys.argv)>2:play(read(path),Path(sys.argv[2]))
    else:main(path)
