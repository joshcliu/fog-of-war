"""Private-world action-gap sampling diagnostic, isolated from production CFR.

Full action tables are offline measurement oracles on retained private worlds.
Each proposal sees only an eight-world pilot and two action values per proposal
world. No true board, opponent action, outcome or full-table optimum guides it.
"""
import argparse
import json
import math
from pathlib import Path
import random
import statistics
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save,sha
from benchmarks.misty_danger_sampling.stratified import partition,allocate,sample,variance,uniform_variance


def gap_design(table, pilot, weighted, draws=32):
    assert len(table)>=2 and len({len(v) for v in table})==1
    n=len(table[0]);assert n and pilot and len(set(pilot))==len(pilot)
    assert all(math.isfinite(v) and -1<=v<=1 for row in table for v in row)
    pilot_means=[statistics.mean(row[i] for i in pilot) for row in table]
    best=sorted(range(len(table)),key=lambda a:(-pilot_means[a],a))[:2]
    gaps=[table[best[0]][i]-table[best[1]][i] for i in range(n)]
    center=pilot_means[best[0]]-pilot_means[best[1]]
    # Half-uniform, bounded 1..5 priority: absolute disagreement, not badness.
    h=[1+4*min(1.,abs(g-center)/2) for g in gaps]
    q=[.5/n+.5*v/sum(h) for v in h]
    groups=partition(gaps)
    masses=[sum(q[i] for i in g) if weighted else len(g)/n for g in groups]
    return groups,allocate(groups,masses,draws),best


def centered(table):
    means=[statistics.mean(col) for col in zip(*table)]
    return [[value-means[i] for i,value in enumerate(row)] for row in table]


def pair_variance(table, groups=None, counts=None, draws=32):
    # Mean over all unordered action-pair gap variances, without O(A^2) work.
    transformed=centered(table)
    terms=[uniform_variance(row,draws) if groups is None else variance(row,groups,counts)
           for row in transformed]
    return 2*sum(terms)/(len(table)-1)


def estimate(table, draw):
    values=[sum(row[i]*w for i,w in draw) for row in table]
    return max(range(len(values)),key=lambda a:(values[a],-a))


def contracts():
    from itertools import combinations
    table=[[.9,.1,-.3,.5,-.8,.2],[.2,.4,-.1,.1,-.5,.3],[-.1,.2,.3,0.,-.8,.4]]
    groups,counts,_=gap_design(table,[0,2],True,4)
    assert sum(counts)==4
    direct=statistics.mean(uniform_variance([a-b for a,b in zip(table[i],table[j])],4)
                           for i,j in combinations(range(3),2))
    assert abs(direct-pair_variance(table,draws=4))<1e-12
    # Adding a common world-dependent term cannot change action gaps/design.
    changed=[[v*.4+.1*(i%2) for i,v in enumerate(row)] for row in table]
    shifted=[[v+.05*(i%3) for i,v in enumerate(row)] for row in changed]
    assert gap_design(changed,[0,2],True,4)==gap_design(shifted,[0,2],True,4)
    assert abs(pair_variance(changed,draws=4)-pair_variance(shifted,draws=4))<1e-12
    from benchmarks.misty_danger_sampling.stratified import contracts as stratum_contracts
    result=stratum_contracts(1901001)
    return dict(passed=True,actionGapVarianceIdentity=True,commonWorldOffsetInvariant=True,
                finitePopulationContracts=result,strengthEvidence=False)


def probe(plan,case,out,stockfish):
    import chess
    from referee import FowBoard,observation,fow_moves
    from benchmarks.misty_belief_rules_audit.redundancy import private_fixture
    from benchmarks.misty_fallback_knowledge.support_audit import reconstruct,risk
    from benchmarks.misty_deadline_contract.adapter import configure
    configure(stockfish)
    from fow_chess.cfr.leaf_eval_stockfish import StockfishLeafEval
    from fow_chess.cfr.leaf_eval import set_king_aware_leaf
    set_king_aware_leaf(False)
    start=time.monotonic();deadline=start+plan['caseSeconds']
    wire,own=private_fixture(ROOT/case['replay'],case['color'])
    rows={r['ply']:r for r in map(json.loads,(ROOT/case['metrics']).read_text().splitlines())}
    first,last=case['plies'];old,new=rows[first],rows[last];side=case['color']=='white'
    assert old['enumerationComplete'] and new['enumerationComplete'] and last==first+2
    assert len(set(old['roots']))==len(old['roots'])==old['currentWorlds']>0
    assert old['move']==own[first] and new['move']==own[last]
    worlds,paths=reconstruct(old['roots'],own[first],[wire[p] for p in range(first,last+1)],side,deadline)
    fens=sorted(worlds);boards=[worlds[f] for f in fens];n=len(boards)
    actions=sorted(new['kingGuard']['counts']);assert len(actions)>=2
    assert n==case['endpointWorlds']==new['currentWorlds'] and 65<=n<=1000
    assert set(new['roots'])<=set(fens)
    assert all(observation(b,side)==wire[last] for b in boards)
    assert all({m.uci() for m in fow_moves(b)}==set(actions) for b in boards)
    risks=[[int(risk(b,a,side)) for b in boards] for a in actions]
    assert {a:[n,sum(v)] for a,v in zip(actions,risks)}==new['kingGuard']['counts']
    # Entire retained-world action table is an offline surrogate measurement.
    # It is never used to choose the pilot moves or the proposal strata.
    table=[];durations=[];sources={}
    with StockfishLeafEval(path=stockfish,use_lean=True,cache_size=4096) as evaluator:
        for a in actions:
            values=[];times=[]
            for board in boards:
                assert time.monotonic()<deadline,'Registered case budget exhausted'
                t=time.monotonic();after=board.copy(stack=False);after.push(chess.Move.from_uci(a))
                if after.king(not side) is None:value,source=1.,'captured-enemy-king'
                elif after.king(side) is None or after.is_attacked_by(not side,after.king(side)):
                    value,source=-1.,'immediate-own-king-loss'
                else:
                    orthodox=chess.Board(after.fen(en_passant='xfen'))
                    if not orthodox.is_valid():value,source=0.,'neutral-orthodox-invalid'
                    else:
                        before=evaluator.fallback_count
                        value,source=evaluator.evaluate(orthodox,side),'stockfish-depth1'
                        assert evaluator.fallback_count==before,'Unexpected evaluator fallback'
                assert math.isfinite(value) and -1<=value<=1
                values.append(value);times.append(time.monotonic()-t);sources[source]=sources.get(source,0)+1
            table.append(values);durations.append(times)
        assert evaluator.restart_count==0
    save(out/'action-table.json',dict(actions=actions,worldFens=fens,values=table,sources=sources,
        decisionInformation='reconstructed private retained worlds only',refereeTruthUsed=False))
    exact=[statistics.mean(row) for row in table];optimum=max(exact)
    rng=random.Random(case['seed']);m=min(plan['proposalLimit'],n);k=plan['draws']
    baseline=pair_variance(table,draws=k);between=pair_variance(table,draws=m)
    variances={arm:[] for arm in ('stratified','weighted')}
    regrets={arm:[] for arm in ('uniform','stratified','weighted')}
    designs=[];costs=[];changes=0
    for pool in range(plan['poolReplicates']):
        assert time.monotonic()<deadline
        indexes=sorted(rng.sample(range(n),m));pilot=rng.sample(range(m),plan['pilotWorlds'])
        local=[[row[i] for i in indexes] for row in table]
        prepared={}
        for arm,weighted in [('stratified',False),('weighted',True)]:
            groups,counts,best=gap_design(local,pilot,weighted,k)
            prepared[arm]=(groups,counts)
            variances[arm].append(pair_variance(local,groups,counts))
        changes+=prepared['stratified'][1]!=prepared['weighted'][1]
        # Model scoring cost only from values that the proposal is allowed to see.
        queries={(a,indexes[i]) for a in range(len(actions)) for i in pilot}
        queries.update((a,i) for a in best for i in indexes)
        costs.append(sum(durations[a][i] for a,i in queries))
        designs.append(dict(poolIndexes=indexes,pilotIndexes=pilot,pilotBestActions=[actions[a] for a in best],
                            counts={a:prepared[a][1] for a in prepared},scoredQueries=len(queries)))
        for _ in range(plan['samplesPerPool']):
            # All controls estimate the SAME uniform-reference action means.
            uniform=[(i,1/k) for i in rng.sample(range(n),k)]
            regrets['uniform'].append(optimum-exact[estimate(table,uniform)])
            for arm in prepared:
                draw=sample(*prepared[arm],rng)
                assert len(draw)==len({i for i,_ in draw})==k
                assert abs(sum(w for _,w in draw)-1)<1e-12
                chosen=estimate(local,draw)
                regrets[arm].append(optimum-exact[chosen])
    totals={a:between+statistics.mean(v) for a,v in variances.items()}
    result=dict(passed=True,case=case,privateWorlds=n,actions=len(actions),sources=sources,
        scalarOracle='uniform mean of per-move terminal-aware depth1 Stockfish on reconstructed retained support',
        uniformPairGapVariance=baseline,proposalMeanGapVariance=between,totalGapVariances=totals,
        gapRatios={a:totals[a]/baseline if baseline else None for a in totals},
        meanDecisionRegret={a:statistics.mean(v) for a,v in regrets.items()},
        decisionSamples=len(regrets['uniform']),allocationChanges=changes,designs=designs,
        meanProposalScoringSeconds=statistics.mean(costs),totalSeconds=time.monotonic()-start,
        actionTableSha256=sha(out/'action-table.json'),strengthEvidence=False,productionIntegration=False,
        refereeTruthUsed=False,fullTableUsedByProposal=False,
        limitations='Offline scalar action-value surrogate, not CFR/Resolve or a calibrated posterior. '
            'Conditional finite-population variance is exact; averaging across fixed pools and decision regrets is Monte Carlo. '
            'Full-table oracle and construction cost are diagnostic only. Proposal cost excludes startup, search and reconstruction; '
            'values may benefit from evaluator caching across offline queries. Mac timing is not Linux timing.')
    save(out/'result.json',result)
    print(json.dumps({k:result[k] for k in ('case','privateWorlds','gapRatios','meanDecisionRegret','meanProposalScoringSeconds')}),flush=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--case',type=int);p.add_argument('--contracts',action='store_true')
    p.add_argument('--output',type=Path);p.add_argument('--stockfish');a=p.parse_args();plan=json.loads(a.plan.read_text())
    if a.contracts:save(a.output/'contracts.json',contracts());return
    if a.case is not None:probe(plan,plan['cases'][a.case],a.output,a.stockfish);return
    with locked_job(a.plan) as job:
        assert sha(job.runtime['stockfish'])==job.runtime['stockfishSha256']
        job.run('contracts',[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),'--contracts','--output',job.out/'contracts'],30)
        results=[]
        for i,case in enumerate(plan['cases']):
            folder=job.run(case['id'],[job.runtime['pythonPath'],__file__,'--plan',a.plan.resolve(),
                '--case',i,'--output',job.out/case['id'],'--stockfish',job.runtime['stockfish']],plan['caseSeconds']+10)
            results.append(json.loads((folder/'result.json').read_text()))
        means={a:statistics.mean(r['meanDecisionRegret'][a] for r in results) for a in ('uniform','stratified','weighted')}
        improved=sum(r['meanDecisionRegret']['weighted']<r['meanDecisionRegret']['uniform'] for r in results)
        worst=max(r['meanDecisionRegret']['weighted']-r['meanDecisionRegret']['uniform'] for r in results)
        cost=statistics.median(r['meanProposalScoringSeconds'] for r in results)
        gate=means['uniform']>0 and means['weighted']<=.9*means['uniform'] and means['weighted']<=.98*means['stratified'] and improved>=8 and worst<=.02 and cost<=.25
        save(job.out/'gate.json',dict(passed=True,mechanismPassed=gate,cases=len(results),meanDecisionRegret=means,
            improvedCases=improved,worstCaseRegretIncrease=worst,medianProposalScoringSeconds=cost,
            strengthEvidence=False,productionIntegration=False,defaultChange=False,
            next='Separate unseen-history, runtime-cost and solver-weight validation required; no strength games authorized.' if gate else
                 'Preserve negative evidence; do not integrate or tune this proposal on these histories.'))


if __name__=='__main__':main()
