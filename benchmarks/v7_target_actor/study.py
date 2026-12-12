"""Train a playable multi-turn policy directly against frozen Fogitos v7, then freeze and evaluate it."""
from collections import Counter
import gzip
import json
from pathlib import Path
import random
import statistics
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v7_target_actor import build, policy, train
from benchmarks.v8_sighting_preparation import study as release
from benchmarks.v6_tactical_sampler.verify_release import check_native

field,grid=release.field,release.grid
read,save=field.read,field.save


def roster(plan, stage, weights):
    rows=[]
    training=stage.startswith('train')
    arms=['training'] if training else ['learned','initial','native']
    for block,opening in enumerate(plan['panels'][stage]):
        for color in field.SIDES:
            for rep in range(2 if training else 1):
                seed=plan['stageSeeds'][stage]+4*block+rep
                for arm in arms:
                    rows.append(dict(id=f'{stage}-{block}-{color}-{rep}-{arm}', stage=stage, block=block,
                        opening=opening, color=color, opponent='v7', arm=arm, replicate=rep,
                        seed=seed, whiteSeed=seed, blackSeed=seed+1000000,
                        weights=weights if arm in ('training','learned') else [0.]*policy.DIM))
    return rows


def command(p,s,side,out,dest):
    use=side==s['color'] and s['arm']!='native'
    worker=out/'brain' if use else ROOT/p['frozenExperiment']/'brain'
    args=field.jobs.actor(p,dest/(side+'.jsonl'),s[side+'Seed'],worker)
    if use:
        args[args.index(str(Path(field.jobs.player.__file__)))]=str(out/'target-player.py')
        args.insert(1,'FOGITOS_TARGET_ACTOR='+json.dumps(s['weights'],separators=(',',':')))
    return [*args,'--laboratory']


def play(p,dest):
    grid.ready(p,dest)
    with patch.object(field,'command',command):
        field.play(p,dest)
    row=read(dest/'audited.json')
    side=row['color']
    grad=[0.]*policy.DIM
    changes=decisions=0
    with gzip.open(dest/'replay.json.gz','rt') as f:
        frames=json.load(f)['frames']
    for s in field.SIDES:
        fname=dest/(s+'.jsonl.gz')
        if not fname.exists():
            assert row['forfeit']
            continue
        with gzip.open(fname,'rt') as stream:
            turns=list(map(json.loads,stream))
        accepted=frames[1+int(s=='black')::2]
        for t,frame in zip(turns,accepted):
            assert frame['move']==t['move']
            if 'targetMenu' not in t:
                continue
            assert t['decisionSource']=='search' and s==side and row['arm']!='native'
            view=t['targetMenu']
            m,pick,score=policy.act(view,t['targetNative'],t['decision'],s=='white',row['weights'],row[s+'Seed'])
            assert m==t['move'] and abs(pick-t['targetProbability'])<1e-10
            assert all(abs(x-y)<1e-10 for x,y in zip(score,t['targetScore'],strict=True))
            decisions+=1
            changes+=int(m!=t['targetNative'])
            grad=[x+y for x,y in zip(grad,score,strict=True)]
        # A missing last decision would bias the terminal policy-gradient estimate.
        if s==side and row['arm']!='native' and len(turns)<len(accepted):
            raise ValueError('incomplete accepted-action training trace')
    save(dest/'audited.json',dict(row,trajectoryScore=grad,changes=changes,policyDecisions=decisions))


def scores(rows,seed):
    arms=('learned','initial','native')
    summaries={}
    for arm in arms:
        rr=[r for r in rows if r['arm']==arm]
        summaries[arm]=dict(games=len(rr),points=sum(r['points'] for r in rr),
            wdl=dict(Counter({label:sum(r['points']==v for r in rr) for label,v in [('W',1),('D',.5),('L',0)]})),
            byColor={c:sum(r['points'] for r in rr if r['color']==c) for c in field.SIDES},
            byStart={k:sum(r['points'] for r in rr if bool(r['opening'])==v) for k,v in [('natural',False),('varied',True)]})
    cells={(r['block'],r['color'],r['arm']):r for r in rows}
    blocks=sorted({r['block'] for r in rows})
    assert len(cells)==len(rows)==len(blocks)*6
    gain={}
    for rival in ('native','initial'):
        strata=[[],[]]
        for b in blocks:
            diff=statistics.mean(cells[b,c,'learned']['points']-cells[b,c,rival]['points'] for c in field.SIDES)
            strata[int(bool(cells[b,'white','native']['opening']))].append(diff)
        rng=random.Random(seed)
        samples=sorted(sum(sum(rng.choices(xs,k=len(xs))) for xs in strata)/len(blocks) for _ in range(10000))
        gain[rival]=dict(pointsPerGame=sum(map(sum,strata))/len(blocks),paired95=[samples[249],samples[9749]])
    return dict(arms=summaries,gain=gain)


def run(p,path):
    pins=p['hashes']|p['remoteHashes']
    for k,h in pins.items():
        assert field.sha(ROOT/k)==h,k
    out=ROOT/p['output']
    out.mkdir(exist_ok=False)
    save(out/'protocol.json',p)
    build.build(ROOT/p['frozenExperiment']/'sources',out)
    save(out/'build.json',{n:field.sha(out/n) for n in ('brain','target-player.py')})
    env=release.scorer_env(ROOT,ROOT/p['modelPython'])
    env['FOW_PRIOR_MODEL']=str(ROOT/p['frozenExperiment']/'model')
    fixed={}
    for side in field.SIDES:
        fixed[side]=check_native(side,[(ROOT/p['frozenExperiment']/'brain',ROOT/p['stockfish'],env),
                                       (out/'brain',ROOT/p['stockfish'],env|{'FOGITOS_TARGET_ACTOR':'enabled'})])
    save(out/'parity.json',fixed)
    with patch.object(release,'__file__',__file__):
        lanes=release.setup_lanes(p,out,path)
    (out/'slots').mkdir()
    (out/'slots/0').touch()
    weights=[0.]*policy.DIM
    for stage in p['panels']:
        specs=roster(p,stage,weights)
        expected={s['id']:s for s in specs}
        with patch.object(field.jobs,'__file__',__file__):
            rows=field.jobs.execute(p,path,stage,specs,lanes)
        assert len(rows)==len(expected) and {r['id'] for r in rows}==expected.keys()
        assert all(all(r[k]==v for k,v in expected[r['id']].items()) for r in rows)
        fails=[r['id'] for r in rows if r['forfeit']]
        if fails or (stage=='safety' and not all(any(r['color']==c and r['changes']>0 for r in rows) for c in field.SIDES)):
            save(out/'result.json',dict(stopped=stage,forfeits=fails,pointsByArm={
                a:sum(r['points'] for r in rows if r['arm']==a) for a in set(r['arm'] for r in rows)}))
            return
        if stage.startswith('train'):
            weights,stats=train.update(weights,rows)
            save(out/(stage+'-update.json'),dict(weights=weights,**stats))
            if stage=='train3':
                save(out/'frozen-actor.json',dict(weights=weights,build=read(out/'build.json'),source=field.sha(path)))
        if stage=='evaluate':
            assert weights==read(out/'frozen-actor.json')['weights']
            result=scores(rows,p['bootstrapSeed'])
            result.update(forfeits=fails,qualifiesForConfirmation=bool(
                result['arms']['learned']['points']>=.60*result['arms']['learned']['games'] and
                all(v['paired95'][0]>0 for v in result['gain'].values())))
            for k,h in pins.items():
                assert field.sha(ROOT/k)==h,k
            save(out/'result.json',result)


if __name__=='__main__':
    path=Path(sys.argv[1]).resolve()
    p=read(path)
    limit=field.bank.shared.limited_bot
    with patch.object(field.bank.shared,'limited_bot',lambda cls,d,n,log:limit(cls,d,1,log)):
        if len(sys.argv)==2:
            with field.bank.compute_slot(p['id']):
                run(p,path)
        elif sys.argv[2]=='--lane':
            with patch.object(field.prior.isolated_bank_study,'ObservedStops',field.prior.PatientStops):
                field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
        else:
            play(p,Path(sys.argv[2]))
