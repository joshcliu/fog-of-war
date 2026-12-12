"""Does an unmodified, fully timed v7 defend the two-move queen attack?"""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
import os
from pathlib import Path
import random
import sys
from types import SimpleNamespace

from benchmarks.v6_live_forks import family as live
from benchmarks.v7_alias_attack.local_check import ROOT, compute_slot, digest, referee, scorer_env, write
from benchmarks.v7_opening_best_response.attack_lines import FrozenLine
from benchmarks.v7_opening_best_response.study import controller


ID = 'local-v7-timed-queen-prefix-2026-11-27-v1'
PLANS = ROOT/'benchmarks/plans'
PLAN = PLANS/(ID+'.json')
PARENT = ROOT/'results/local-v7-short-attack-best-response-2026-11-27-v1'


def register():
    parent = json.loads((PLANS/(PARENT.name+'.json')).read_bytes())
    frozen = json.loads((PARENT/'frozen.json').read_bytes())
    assert frozen['keys']=={'white':2,'black':0}
    assert frozen['sha256']==digest(PARENT/'policy.json')
    paths = [PARENT/'policy.json', PARENT/'frozen.json', PARENT/'white-options.json', Path(__file__).resolve()]
    pins = dict(parent['pins'])
    pins.update({str(f.relative_to(ROOT)):digest(f) for f in paths})
    p = {k:parent[k] for k in ('brain','reader','engine','model')}
    write(PLAN,p|dict(id=ID,output='results/'+ID,pins=pins,seeds=[3423000001+2048*i for i in range(24)],
         orderSeed=3425809121,bootstrapSeed=3425907463,
         eligibility='Run only if the original 96-game fixed-work assessment qualified. Absence of a qualifying result stops this study. The table, native brain and sampler are pinned before the fixed-work assessment closes.',
         comparison='24 fresh natural-start pairs. White uses the frozen private table in one arm and an empty table in the other. Black is the ordinary uninstrumented release-source Mac v7 in both. Use the ordinary 180+2 bank and zero fixed-round override for both actors, allowing concurrent solver and expansion workers as in normal play. Two local lanes. Randomize arm order within each seed. Play until a natural terminal or four plies. Nonterminal endings have unknown outcome and earn no imputed game points.',
         gate='Require an early White king win in >=12/24 candidate games, a strictly positive lower bound on its gain in early-win rate over ordinary play in a 95% paired seed bootstrap, no backstop moves or operational errors, and >4 reported refinement iterations on at least 90% of Black second moves across both arms. Report both move sequences, banks, observed search work and early wins. Qualifies the table for independent full-length timed Linux games. This short mechanism test cannot establish a strength score.'))


def game(p, out, seed, arm, table):
    out.mkdir()
    policy=FrozenLine('white',table if arm=='candidate' else {})
    g=live.Game()
    sides=[]
    with ExitStack() as scope:
        for color in (0,1):
            args=SimpleNamespace(brain=str(ROOT/p['reader' if color==0 else 'brain']),engine=str(ROOT/p['engine']),
                                 seed=seed+1000000*color,role='candidate',rounds=0,laboratory=False,planner=policy)
            seat=live.Seat(controller() if color==0 else live.CONTROL,args,'wb'[color])
            scope.callback(seat.close)
            sides.append(seat)
        result=live.play(g,sides,limit=4)
    live.log_game(out,'prefix',g,result or dict(result='*',reason='four-ply observation boundary',failedSide=None))
    if result and result['failedSide']:
        raise RuntimeError(f'{out}: {result}')
    board=referee.FowBoard()
    repetitions=Counter([referee.position_key(board)])
    for before, after in zip(g.frames,g.frames[1:]):
        assert referee.outcome(board,repetitions) is None
        side=int(not board.turn)
        board.push(board.parse_uci(after['move']))
        repetitions[referee.position_key(board)]+=1
        assert after==referee.make_frame(board,after['clocks'],after['move'])
        assert after['clocks'][1-side]==before['clocks'][1-side]
        assert 0<after['clocks'][side]<=before['clocks'][side]+2.001
    assert referee.outcome(board,repetitions)==((result['result'],result['reason']) if result else None)
    assert result or len(g.trace)==4
    for idx, key, native, actual in policy.decisions:
        assert g.trace[2*idx-2]['move']==actual
    row=dict(arm=arm,seed=seed,moves=[r['move'] for r in g.trace],
             work=[r.get('iterations') for r in g.trace],sources=[r['decisionSource'] for r in g.trace],
             switched=[n!=a for _,_,n,a in policy.decisions], result=result, clocks=[f['clocks'] for f in g.frames],
             earlyWhiteWin=bool(result and result['result']=='1-0' and result['reason']=='King capturable'))
    write(out/'receipt.json',row)
    if any(s!='search' for s in row['sources']):
        raise RuntimeError(f'Unexpected decision source, see {out}')
    return row


def run(p):
    out=ROOT/p['output']
    out.mkdir(exist_ok=False)
    assert all(digest(ROOT/f)==h for f,h in p['pins'].items())
    assessment=json.loads((PARENT/'result.json').read_bytes())
    if not assessment.get('assessment',{}).get('qualifies'):
        write(out/'result.json',dict(eligible=False,reason='Parent missed its prospective assessment gate',games=0))
        return
    table=json.loads((PARENT/'policy.json').read_bytes())['white']
    os.environ.update(scorer_env(ROOT,sys.executable), FOW_PRIOR_MODEL=str(ROOT/p['model']),
                      FOGITOS_TARGET_ACTOR='1', OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1')
    def pair(seed):
        order=['native','candidate']
        random.Random(p['orderSeed']+seed).shuffle(order)
        return {arm:game(p,out/f'{seed}-{arm}',seed,arm,table) for arm in order}
    with ThreadPoolExecutor(max_workers=2) as pool:
        rows=list(pool.map(pair,p['seeds']))
    n=len(rows)
    delta=[int(r['candidate']['earlyWhiteWin'])-int(r['native']['earlyWhiteWin']) for r in rows]
    rng=random.Random(p['bootstrapSeed'])
    boot=sorted(sum(rng.choices(delta,k=n))/n for _ in range(5000))
    wins={a:sum(r[a]['earlyWhiteWin'] for r in rows) for a in ('candidate','native')}
    iterations=[r[a]['work'][3] for r in rows for a in ('candidate','native') if len(r[a]['work'])==4]
    deep=sum(x is not None and x>4 for x in iterations)
    qualifies=wins['candidate']>=12 and boot[124]>0 and bool(iterations) and deep>=.9*len(iterations)
    write(out/'result.json',dict(eligible=True,pairs=n,earlyWhiteWins=wins,paired95=[boot[124],boot[4874]],
          secondBlackIterationsAboveFour=deep,secondBlackDecisions=len(iterations),qualifies=qualifies,rows=rows))


if __name__=='__main__':
    if sys.argv[1:]==['register']:
        register()
    elif not sys.argv[1:]:
        with compute_slot(ID):
            run(json.loads(PLAN.read_bytes()))
    else:
        raise SystemExit('use register or no arguments')
