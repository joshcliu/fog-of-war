"""Separate the first pawn break from the later knight move across three White starts."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import gzip
import json
import os
from pathlib import Path
import random
import statistics
import sys
from types import SimpleNamespace

from benchmarks.greek_gift_model.expert_choice_study import audit_frames
from benchmarks.v6_live_forks import family as live
from benchmarks.v7_alias_attack.local_check import ROOT, compute_slot, digest, scorer_env, write
from benchmarks.v7_opening_best_response.policy import OpeningPolicy
from benchmarks.v7_opening_best_response.study import controller


ID = 'local-v7-opening-pawn-break-forks-2026-11-27-v1'
PLANS = ROOT/'benchmarks/plans'
ARMS = ('d5','c5','c5knight')


class PrescribedWhite:
    def __init__(self, move):
        self.first = move

    def choose(self, views, previous, turn, native, menu):
        return self.first if turn==1 else native


def play(p,case,arm,table,folder):
    folder.mkdir()
    root = p['blackRoot']
    moves = table.copy() if arm=='c5knight' else {root:'c7c5' if arm=='c5' else 'd7d5'}
    planner = OpeningPolicy('black',{},moves)
    game = live.Game()
    with ExitStack() as scope:
        seats = []
        for idx,policy in enumerate((PrescribedWhite(case['first']),planner)):
            args = SimpleNamespace(brain=str(ROOT/p['reader' if idx else 'brain']),engine=str(ROOT/p['engine']),
                                   role='candidate',seed=case['seed']+1000000*idx,rounds=4,
                                   laboratory=False,planner=policy)
            actor = live.Seat(controller(),args,'wb'[idx])
            scope.callback(actor.close)
            seats.append(actor)
        for ply,expected in enumerate((case['first'],moves[root])):
            row,failure = live.decide(game,seats)
            assert failure is None and row['move']==expected and row['decisionSource']=='search'
            bank = case['clocks'][ply]
            assert game.clocks[1-ply]==bank[1-ply] and bank[ply]>=2.
            game.clocks[ply] = bank[ply]-2.
            assert live.commit(game,row) is None and game.frames[-1]['clocks']==bank
        assert planner.decisions[0][1]==root
        result = live.play(game,seats)
    live.log_game(folder,'game',game,result)
    assert result and result['failedSide'] is None,result
    audit_frames(dict(frames=game.frames,**result),800)
    points = .5 if result['result']=='1/2-1/2' else float(result['result']=='0-1')
    row = dict(arm=arm,seed=case['seed'],opening=case['first'],points=points,outcome=result,
               whiteSecond=game.frames[3]['move'],afterBlackViewChanged=game.frames[1]['white']!=game.frames[2]['white'],
               secondKnightChanged=any(n==2 and a!=b for n,k,a,b in planner.decisions),
               blackChoices=planner.decisions[:2],plies=len(game.trace))
    write(folder/'receipt.json',row)
    return row


def summary(rows,p):
    strata = {}
    for name in p['openers']:
        cohort = [r for r in rows if r['opening']==name]
        scores = {a:{r['seed']:r['points'] for r in cohort if r['arm']==a} for a in ARMS}
        assert set(scores['d5'])==set(scores['c5'])==set(scores['c5knight']) and len(scores['d5'])==p['perOpening']
        strata[name] = dict(points={a:sum(v.values()) for a,v in scores.items()},
                            firstEffects=[scores['c5'][s]-scores['d5'][s] for s in scores['d5']],
                            knightEffects=[scores['c5knight'][s]-scores['c5'][s] for s in scores['d5']],
                            whiteReplies={a:Counter(r['whiteSecond'] for r in cohort if r['arm']==a) for a in ARMS},
                            knightChanges=sum(r['secondKnightChanged'] for r in cohort if r['arm']=='c5knight'))
    rng = random.Random(p['bootstrapSeed'])
    effects = {}
    for key in ('firstEffects','knightEffects'):
        values = [st[key] for st in strata.values()]
        means = [statistics.mean(v) for v in values]
        boot = sorted(statistics.mean(statistics.mean(rng.choices(v,k=len(v))) for v in values) for _ in range(5000))
        effects[key] = dict(gain=statistics.mean(means),stratifiedPaired95=[boot[124],boot[4874]],
                            positiveStrata=sum(m>0 for m in means))
    first = effects['firstEffects']
    return dict(games=len(rows),strata=strata,effects=effects,forfeits=0,
                supportsTransfer=first['positiveStrata']>=2 and first['stratifiedPaired95'][0]>0)


def run(p):
    assert all(digest(ROOT/f)==h for f,h in p['pins'].items())
    dest = ROOT/p['output']
    dest.mkdir(exist_ok=False)
    os.environ.update(scorer_env(ROOT,sys.executable),FOW_PRIOR_MODEL=str(ROOT/p['model']),
                      FOGITOS_TARGET_ACTOR='1',OPENBLAS_NUM_THREADS='1',OMP_NUM_THREADS='1')
    table = json.loads((ROOT/p['policy']).read_bytes())['black']
    rows = []
    # Each local lane owns both actors for its case. The three arms play in
    # randomized order on that lane, with independent processes and shared seeds.
    def block(item):
        i,case = item
        order = list(ARMS)
        random.Random(case['orderSeed']).shuffle(order)
        return [play(p,case,a,table,dest/f'{i}-{a}') for a in order]
    with ThreadPoolExecutor(max_workers=2) as pool:
        for start in range(0,len(p['cases']),2):
            batch = list(enumerate(p['cases'][start:start+2],start))
            for (i,_),block_rows in zip(batch,pool.map(block,batch),strict=True):
                rows.extend(block_rows)
                print(i+1,'of',len(p['cases']),'paired starts',flush=True)
    write(dest/'result.json',dict(summary=summary(rows,p),games=rows))


def register():
    parent = PLANS/'local-v7-natural-opening-best-response-2026-11-27-v1.json'
    old = json.loads(parent.read_bytes())
    archive = ROOT/old['output']
    review = json.loads((archive/'replay-review.json').read_bytes())
    assert not review['assessment']['qualifies'] and review['verifiedAssessmentGames']==96
    census = ROOT/'results/local-v7-natural-opener-census-2026-11-27-v1.json'
    source = sorted(json.loads(census.read_bytes())['games'],key=lambda r:r['seed'])
    openers = ['e2e4','d2d4','c2c4']
    chosen = [[r for r in source if r['white']==opening][:12] for opening in openers]
    assert all(len(st)==12 for st in chosen)
    cases = []
    for triple in zip(*chosen,strict=True):
        for r in triple:
            path = ROOT/r['path']
            assert digest(path)==r['sha256']
            with gzip.open(path,'rt') as f:
                frames = json.load(f)['frames'][:3]
            assert frames[1]['move']==r['white']
            i = len(cases)
            cases.append(dict(first=r['white'],source=r['path'],sha256=r['sha256'],
                              clocks=[frame['clocks'] for frame in frames[1:3]],
                              seed=3398900001+i*2048,orderSeed=20487631+i))
    p = {k:old[k] for k in ('brain','reader','engine','model')}
    root = next(r['key'] for r in review['frozenMoves']['black'] if r['turn']==1)
    p.update(id=ID,output='results/'+ID,blackRoot=root,policy=str((archive/'policy.json').relative_to(ROOT)),
             openers=openers,perOpening=12,bootstrapSeed=3398800701,cases=cases,
             design='Post-screen mechanism study. In the original natural-start assessment, the fixed-work White opponent opened e4 in 21 of 24 seeds. Test the first Black pawn break separately from the conditional second Black knight move. Stratify the first White move equally across e4, d4 and c4. Choose the first 12 archived timed-Linux replay seeds in each stratum by seed number. Import only White’s first move and the first two post-move clocks. Use independent fresh game seeds in fixed-work Mac continuations. White is frozen-source v7 after the prescribed opening move. Black receives only its own private transcript and acts through the same reader in each arm. The selector cannot see the stratum. One arm always starts d5, one always starts c5, and one uses the sealed c5 plus conditional Nc6 table. All other Black decisions are v7. Enforce identical archived bank for both players after the first two plies. Randomize arm order within each triple and charge normal elapsed time and 2s increment thereafter. Two local lanes under one compute lock. No model fitting.',
             evaluation='Report points, W/D/L, White replies, visibility and second-turn activation per stratum. Compare c5 minus d5, then the incremental knight rule relative to c5 alone. Bootstrap seed blocks within each prespecified opening, weighting the three openings equally. At least two positive opening strata and a positive lower paired 95% bound support transfer of the pawn break across these starts. Remaining positive effects limited to one stratum indicate a specific target matchup. Record all failures and stop on errors. A color-specific causal diagnostic with prescribed White first moves and four-round Mac continuations cannot qualify a Linux release or overturn the earlier whole-game gate.')
    files = [parent,archive/'replay-review.json',archive/'policy.json',census,Path(__file__),ROOT/'benchmarks/v7_opening_best_response/study.py',
             ROOT/'benchmarks/v7_opening_best_response/policy.py',ROOT/'benchmarks/v7_alias_attack/local_check.py',
             ROOT/'benchmarks/v6_live_forks/controller.py',ROOT/'benchmarks/v6_live_forks/family.py',
             ROOT/'benchmarks/v5_deadline_reserve/player.py',ROOT/'vendor/mit-starter/referee.py',
             ROOT/p['reader'],ROOT/p['brain'],ROOT/p['engine'],*list((ROOT/p['model']).glob('*.npz'))]
    p['pins'] = {str(f.resolve().relative_to(ROOT)):digest(f) for f in files}
    write(PLANS/(ID+'.json'),p)


if __name__=='__main__':
    if sys.argv[1:]==['register']:
        register()
    else:
        plan = json.loads((PLANS/(ID+'.json')).read_bytes())
        with compute_slot(ID):
            run(plan)
