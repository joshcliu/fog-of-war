"""Substitute one White decision in each of the 28 archived 1.d4 d5 games."""
from collections import Counter
from contextlib import ExitStack
import gzip
import json
import os
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
import random
import shutil
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.greek_gift_model import expert_choice_study as forks
from benchmarks.greek_gift_model.audit_expert_forks import check_game

shared = forks.shared
MOVES = {'Bf4':'c1f4', 'c4':'c2c4'}
NAME = 'sketch5-v7-bf4-c4-forks-2026-11-22-v1'
SOURCE = ROOT/'results/sketch5-v7-connected-book-200-2026-11-22-v1'
PLAN = ROOT/'benchmarks/plans'/f'{NAME}.json'
ROSTER = ROOT/'results/v7-bf4-c4-fork-origins-2026-11-22-v1/cases.json'


def origins():
    cases = []
    for line in (SOURCE/'match-closed.jsonl').read_text().splitlines():
        closed = json.loads(line)
        assert closed['ok']
        row = closed['row']
        first = next((entry for entry in row['opening'] if entry['played']!=entry['native']), None)
        if row['color']!='white' or not first or (first['turn'],first['native'],first['played'])!=(2,MOVES['c4'],MOVES['Bf4']):
            continue
        folder = SOURCE/'match'/row['id']
        with gzip.open(folder/'replay.json.gz','rt') as f: frames=json.load(f)['frames']
        traces=[]
        for side in ('white','black'):
            with gzip.open(folder/(side+'.jsonl.gz'),'rt') as f:
                traces.append([json.loads(line) for line in f][:2])
        assert frames[1]['move']=='d2d4' and frames[2]['move']=='d7d5' and frames[3]['move']==MOVES['Bf4']
        assert traces[0][1]['bookNative']==MOVES['c4'] and traces[0][1]['move']==MOVES['Bf4']
        assert {row['whiteSeed'],row['blackSeed']}=={row['seed'],row['seed']+1000000}
        commands=forks.read(folder/'receipt.json')['commands']
        seeds=[int(cmd[cmd.index('--seed')+1]) for cmd in commands]
        assert seeds==[row['whiteSeed'],row['blackSeed']]
        cases.append(dict(id=row['id'],side='white',ply=2,native=MOVES['c4'],expert=MOVES['Bf4'],
            originalSeed=row['seed'],seatSeeds=seeds,prefix=frames[:3],postDecisionClocks=frames[3]['clocks'],
            whiteKey=traces[0][1]['bookKey'],archivedSearch=[{k:t[k] for k in ('choice','positions','rootWorlds','iterations','carriedWorlds')}
                for t in (traces[0][0],traces[1][0],traces[0][1])],
            sourceHashes={f:shared.sha(folder/f) for f in ('replay.json.gz','spec.json','receipt.json','white.jsonl.gz','black.jsonl.gz')}))
    cases.sort(key=lambda r:r['id'])
    assert len(cases)==len({r['id'] for r in cases})==len({r['originalSeed'] for r in cases})==28
    for i,r in enumerate(cases):r['futureSeeds']=[2793200001+8*i]
    return cases


def init():
    old=forks.read(ROOT/'benchmarks/plans/sketch5-v7-expert-choice-forks-2026-11-22-v1.json')
    p={k:old[k] for k in ('frozenExperiment','modelPython','stockfish','resources','remoteHashes')}
    p['resources']=dict(p['resources'],maximumWorkers=28)
    lab=ROOT/old['output']/'brain'
    assert shared.sha(lab)==forks.read(lab.parent/'build.json')['brain']
    cases=origins()
    assert not ROSTER.exists() and not PLAN.exists()
    ROSTER.parent.mkdir(exist_ok=False);shared.save(ROSTER,dict(cases=cases))
    files=[Path(__file__).resolve(),ROOT/'benchmarks/greek_gift_model/expert_choice_study.py',
        ROOT/'benchmarks/greek_gift_model/build_expert_forks.py',ROOT/'benchmarks/greek_gift_model/audit_expert_forks.py',
        ROOT/'scripts/remote_compute.py',ROOT/'scripts/remote_worker.py',ROSTER]
    hashes={str(f.relative_to(ROOT)):shared.sha(f) for f in files}
    for key in hashes.keys() & p['remoteHashes'].keys():
        assert hashes[key]==p['remoteHashes'].pop(key)
    for f in (lab,lab.parent/'build.json',SOURCE/'match-closed.jsonl',SOURCE/'result.json'):
        p['remoteHashes'][str(f.relative_to(ROOT))]=shared.sha(f)
    p.update(id=NAME,output=f'results/{NAME}',roster=str(ROSTER.relative_to(ROOT)),laboratory=str(lab.relative_to(ROOT)),
        hashes=hashes,clock=[180,2],bootstrapSeed=2793290001,
        design='Every one of the 28 previously identified first switches on White turn two. Reconstruct each parent once from the original seat seeds, recorded private observations, accepted moves and exact clock balances, including original focal time charge. Clone both seats after the shared search. Force either c1f4 or c2c4, credit the identical increment, then play both arms to a terminal result with ordinary v7 and no book. Independent fresh future streams by game, common within a pair. Alternate randomized arm order. No exclusions on refreshed native choices, outcomes or clocks.',
        qualification='Two frozen-binary fixed-work comparisons. Fork an identical action twice in each and require identical continuations, snapshots, clocks and RNG probes. Audit every terminal replay against the official referee. Count forfeits. Stop on audit or infrastructure failure.',
        analysis='White game points for both moves, improved/tied/worse matched outcomes, two-sided paired 95% bootstrap interval on mean difference over 28 seeds, and counts by terminal result. A positive lower bound with no forfeits supports Bf4 for this observed opening under these continuation policies. Clocked prefix search is reconstructed; these selected trials repeat one private history and are not fresh broad opening validation.')
    shared.save(PLAN,p)


def rebuild(p,case,binary,rounds,scope):
    # The legacy fork helper normally assigns its base seed to White. The
    # archived match alternated that assignment, so restore each seat explicitly.
    origin=dict(case,futureSeeds=[case['originalSeed']])
    mapping=dict(zip((case['originalSeed'],case['originalSeed']+1000000),case['seatSeeds'],strict=True))
    def seat_config(**kwargs):
        kwargs['seed']=mapping[kwargs['seed']]
        return SimpleNamespace(**kwargs)
    with patch.object(forks,'SimpleNamespace',seat_config):
        return forks.replay_private_prefix(p,origin,binary,rounds,scope)


def pair(p,case,out,fixed,index):
    frozen=ROOT/p['frozenExperiment']
    os.environ.update(FOW_TACTICAL32='tactical',FOW_STREAMED_SEARCH='0',FOW_PRIOR_MODEL=str(frozen/'model'),
        FOW_PRIOR_SCRIPT=str(ROOT/'benchmarks/v6_tactical_sampler/server.py'),FOW_PRIOR_PYTHON=str(ROOT/p['modelPython']),
        OMP_NUM_THREADS='1',MKL_NUM_THREADS='1',OPENBLAS_NUM_THREADS='1')
    if fixed:
        with ExitStack() as scope:
            _,_,released=rebuild(p,case,frozen/'brain',8,scope)
    with ExitStack() as scope:
        g,seats,logs=rebuild(p,case,ROOT/p['laboratory'],8 if fixed else 0,scope)
        if fixed: assert logs==released, 'snapshot instrumentation changed release prefix'
        assert len(logs)==3 and all(x['positions']==y['positions'] for x,y in zip(logs,case['archivedSearch']))
        shared.save(out/'endpoint.json',dict(id=case['id'],clocks=case['prefix'][-1]['clocks'],post=case['postDecisionClocks'],rebuilt=logs,archive=case['archivedSearch']))
        seed=2793295001+8*index if fixed else case['futureSeeds'][0]
        order=list(MOVES)
        random.Random(seed).shuffle(order)
        receipts={}
        scores={}
        for arm in order:
            action=MOVES['Bf4' if fixed else arm]
            res=forks.continuation(g,seats,case,action,seed,out,arm,fixed)
            receipts[arm]=res
            if not fixed:
                scores[arm],_=check_game(case,out/(arm+'.json.gz'),action,res['outcome'])
        a,b=receipts.values()
        assert a['postDecisionClocks']==b['postDecisionClocks']==case['postDecisionClocks'] and a['probes']==b['probes']
        assert all(x['seq']==y['seq'] and x['workers']==y['workers'] for x,y in zip(a['snapshot'],b['snapshot'],strict=True))
        if fixed:
            assert a['outcome']==b['outcome'] and a['moves']==b['moves'] and not a['outcome'].get('failedSide')
        shared.save(out/'branches.json',dict(id=case['id'],seed=seed,order=order,arms=receipts))
        return dict(id=case['id'],seed=seed,order=order,scores=scores,rebuiltChoice=logs[-1]['choice'],outcomes={k:v['outcome'] for k,v in receipts.items()})


def summary(rows,bootstrap_seed):
    assert len(rows)==len({r['id'] for r in rows})==len({r['seed'] for r in rows})==28
    rows=sorted(rows,key=lambda r:r['id'])
    diffs=[r['scores']['Bf4']-r['scores']['c4'] for r in rows]
    rng=random.Random(bootstrap_seed)
    boot=sorted(sum(rng.choices(diffs,k=len(rows)))/len(rows) for _ in range(40000))
    return dict(status='complete',pairs=len(rows),games=2*len(rows),
        points={arm:sum(r['scores'][arm] for r in rows) for arm in MOVES},
        outcomes={arm:dict(Counter(r['outcomes'][arm]['result'] for r in rows)) for arm in MOVES},
        improved=sum(v>0 for v in diffs),equal=diffs.count(0),worse=sum(v<0 for v in diffs),
        gains=dict(Counter(diffs)),meanDifference=sum(diffs)/len(rows),paired95=[boot[999],boot[38999]],
        rebuiltChoices=dict(Counter(r['rebuiltChoice'] for r in rows)),
        forfeits=[(r['id'],arm,v['failedSide']) for r in rows for arm,v in r['outcomes'].items() if v.get('failedSide')])


def run(p,cases,out):
    assert forks.state()==1 and origins()==cases
    for name,digest in (p['hashes']|p['remoteHashes']).items():assert shared.sha(ROOT/name)==digest,name
    out.mkdir(exist_ok=False)
    shutil.copyfile(PLAN,out/'protocol.json')
    allocation=shared.hardware(p['resources'],len(cases))
    shared.save(out/'allocation.json',allocation)
    lanes=shared.bounded.LANES=allocation['lanes']
    for stage,ids in [('qualification',[0,27]),('forks',list(range(28)))]:
        def one(i,lane):
            folder=out/stage/str(i);folder.mkdir(parents=True,exist_ok=False)
            rec=shared.bounded.run_logged([sys.executable,'-Bu',__file__,stage,str(i)],folder/'worker',lane,timeout=2400)
            if rec['returncode']:raise RuntimeError((folder/'worker/stderr.txt').read_text()[-1200:])
            return dict(ok=True,row=forks.read(folder/'receipt.json'))
        def publish(row):
            with (out/(stage+'-closed.jsonl')).open('a') as f:print(json.dumps(row),file=f)
        closed=shared.schedule(ids,lanes,one,publish)
        if not all(r['ok'] for r in closed) or len(closed)!=len(ids):
            shared.save(out/'failure.json',dict(stage=stage,closed=closed));raise RuntimeError('Incomplete '+stage)
        if stage=='forks':shared.save(out/'result.json',summary([r['row'] for r in closed],p['bootstrapSeed']))


if __name__=='__main__':
    if sys.argv[1:] == ['--register']:
        init()
    else:
        plan=forks.read(PLAN)
        roster=forks.read(ROOT/plan['roster'])['cases']
        output=ROOT/plan['output']
        if len(sys.argv)==1:
            with forks.compute_slot(NAME):run(plan,roster,output)
        else:
            stage=sys.argv[1];idx=int(sys.argv[2]);assert stage in ('qualification','forks')
            folder=output/stage/str(idx)
            shared.save(folder/'receipt.json',pair(plan,roster[idx],folder,stage=='qualification',idx))
