"""Prerecorded private-pool diagnostic, exclusive local compute only."""
import argparse
from fractions import Fraction
import itertools
import json
from pathlib import Path
import random
import statistics
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save
from benchmarks.misty_tactical_coverage.sampling import sample,groups_for,draw,feature


def contracts(out):
    import chess
    # Exact marginal enumeration, with completion deliberately depending on
    # whether the proposal contains item zero. No Monte Carlo tolerance.
    total={i:Fraction(0) for i in range(8)}
    pools=list(itertools.combinations(range(8),4))
    for pool in pools:
        groups=groups_for(list(pool),[(i%3,i) for i in pool],2,random.Random(1))
        outcomes=list(itertools.product(*groups)) if 0 in pool else list(itertools.combinations(pool,2))
        for selected in outcomes:
            for i in selected:total[i]+=Fraction(1,len(pools)*len(outcomes))
    assert set(total.values())=={Fraction(1,4)}
    ordinary=chess.Board(); assert feature(ordinary,True)[0]==0
    danger=chess.Board('4k3/8/8/8/8/4r3/8/4K3 w - - 0 1')
    assert feature(danger,True)[0] & chess.BB_E1
    near=chess.Board('4k3/8/8/8/8/p7/8/4K3 w - - 0 1')
    assert feature(near,True)[2] & chess.BB_A3
    assert feature(near.mirror(),False)[2] & chess.BB_A6
    fens=[]
    for sq in [chess.A8,chess.B8,chess.C8,chess.D8,chess.E8,chess.F8,chess.G8,chess.H8]:
        b=chess.Board(None);b.set_piece_at(chess.E1,chess.Piece(chess.KING,True))
        b.set_piece_at(sq,chess.Piece(chess.KING,False));fens.append(b.fen())
    roots,event=sample(fens,True,72500101,count=2,pool_cap=4,seconds=0)
    pool=random.Random('72500101:pool').sample(fens,4)
    assert roots==random.Random('72500101:roots').sample(pool,2)
    assert event['branch']=='same-pool-uniform' and event['featureCalls']==0
    roots,event=sample(fens,True,72500101,count=2,pool_cap=4,seconds=1)
    assert event['branch']=='stratified' and len(set(roots))==2 and set(roots)<=set(pool)
    assert sample(fens,True,1,count=128)[0]==fens
    try:sample([fens[0],fens[0]],True,1)
    except ValueError:pass
    else:raise AssertionError('Duplicate support accepted')
    # Inject a deterministic expiry after one feature; preserve that same pool.
    ticks=iter([0,0,.2,.2]); roots,event=sample(fens,True,72500101,count=2,pool_cap=4,
        clock=lambda:next(ticks),seconds=.1)
    assert roots==random.Random('72500101:roots').sample(pool,2) and event['featureCalls']==1
    save(out/'result.json',dict(passed=True,exactMarginal='1/4 for all8states',
        completionDependentPools=len(pools),checks=10,strengthEvidence=False))


def case_probe(plan,index,stockfish,out):
    from benchmarks.misty_deadline_contract.adapter import configure
    configure(stockfish)
    from referee import FowBoard,observation,fow_moves
    from fow_chess.cfr.leaf_eval_stockfish import StockfishLeafEval
    from fow_chess.cfr.leaf_eval import set_king_aware_leaf
    from benchmarks.misty_balanced_roots_v2.runtime import terminal_score
    set_king_aware_leaf(False)
    c=plan['cases'][index];source=json.loads((ROOT/c['path']).read_text())
    fens=source['selectedFens'];side=source['side'];actions=sorted(source['legalMoves'])
    assert len(fens)==c['worlds'] and len(set(fens))==len(fens)
    worlds=[FowBoard(f) for f in fens]
    assert all(observation(b,side)==source['observation'] for b in worlds)
    assert all(sorted(m.uci() for m in fow_moves(b))==actions for b in worlds)
    end=time.monotonic()+plan['caseSeconds']-10
    def check(reserve=0):assert time.monotonic()<end,'registered case deadline'
    attempts=[]
    for rep in range(plan['replicates']):
        check();seed=c['seed']+rep
        selected,event=sample(fens,side,seed,seconds=plan['preparationSeconds'])
        attempts.append(dict(seed=seed,event=event,structured128=selected,
            uniform128=random.Random(f'{seed}:uniform128').sample(fens,min(128,len(fens))),
            uniform32=random.Random(f'{seed}:uniform32').sample(fens,min(32,len(fens)))))
    save(out/'samples.json',attempts)
    # A post-sampling scalar reference on the retained pool, not true game value.
    with StockfishLeafEval(path=stockfish,use_lean=True,cache_size=4096) as evaluator:
        table=[[terminal_score(b,a,side,evaluator,check) for b in worlds] for a in actions]
        assert evaluator.fallback_count==evaluator.restart_count==0
    save(out/'action-table.json',dict(fens=fens,actions=actions,values=table,refereeTruthUsed=False))
    full=[statistics.mean(row) for row in table];optimum=max(full);lookup={f:i for i,f in enumerate(fens)}
    regrets={arm:[] for arm in ['uniform32','uniform128','structured128']}
    for trial in attempts:
        for arm in regrets:
            indices=[lookup[f] for f in trial[arm]]
            values=[statistics.mean(row[i] for i in indices) for row in table]
            best=max(range(len(actions)),key=lambda i:values[i])
            regrets[arm].append(optimum-full[best])
    save(out/'result.json',dict(passed=True,case=c,worlds=len(worlds),actions=len(actions),
        regrets=regrets,meanRegret={a:statistics.mean(v) for a,v in regrets.items()},
        preparationSeconds=[a['event']['seconds'] for a in attempts],
        stratified=sum(a['event']['branch']=='stratified' for a in attempts),
        eligibleForStratification=len(fens)>=256,strengthEvidence=False))


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--contracts',action='store_true');p.add_argument('--case',type=int)
    p.add_argument('--stockfish');p.add_argument('--output',type=Path);a=p.parse_args();plan=json.loads(a.plan.read_text())
    if a.contracts:contracts(a.output);return
    if a.case is not None:case_probe(plan,a.case,a.stockfish,a.output);return
    with locked_job(a.plan) as job:
        base=[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve()]
        job.run('contracts',[*base,'--contracts','--output',job.out/'contracts'],30)
        results=[]
        for i,c in enumerate(plan['cases']):
            folder=job.run(c['id'],[*base,'--case',i,'--stockfish',job.runtime['stockfish'],
                '--output',job.out/c['id']],plan['caseSeconds'])
            results.append(json.loads((folder/'result.json').read_text()))
        useful=[r for r in results if r['worlds']>=256]
        means={a:statistics.mean(r['meanRegret'][a] for r in useful) for a in ['uniform32','uniform128','structured128']}
        times=[s for r in useful for s in r['preparationSeconds']]
        breadth=means['uniform32']>0 and means['uniform128']<=.8*means['uniform32']
        improved=sum(r['meanRegret']['structured128']<r['meanRegret']['uniform128'] for r in useful)
        structured=(means['uniform128']>0 and means['structured128']<=.9*means['uniform128'] and improved>=3
            and max(r['meanRegret']['structured128']-r['meanRegret']['uniform128'] for r in useful)<=.01
            and statistics.median(times)<=plan['preparationSeconds'] and max(times)<=.3
            and sum(r['stratified'] for r in useful)>=.9*len(useful)*plan['replicates'])
        save(job.out/'gate.json',dict(passed=True,integrityPassed=True,breadthMechanismPassed=breadth,
            structuredMechanismPassed=structured,cases=len(results),largeCases=len(useful),meanRegret=means,
            improvedLargeCases=improved,medianPreparationSeconds=statistics.median(times),
            maximumPreparationSeconds=max(times),selected='structured128' if structured and breadth else 'uniform128' if breadth else None,
            strengthEvidence=False,defaultChanged=False,newGames=0,
            next='Development diagnostic only. Any selected design requires full-controller budget/parity/safety checks and fresh validation; no automatic games or promotion.'))


if __name__=='__main__':main()
