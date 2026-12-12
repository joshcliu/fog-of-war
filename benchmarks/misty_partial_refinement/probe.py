"""Private-tree mechanism probe; no production source mutation or new games."""
import json
import os
from pathlib import Path
import time
from unittest.mock import patch

from benchmarks.misty_partial_refinement.analysis import analyse, snapshot


def native_check(engine, tree, result):
    roots = result['rootInfos']
    infos = {}
    for n in tree['nodes'].values():
        if n['children']:
            infos[n['info']] = n['keys']
    before = {i: {k: [engine.regret_get(i,k), engine.visit_count_get(i,k),
                           engine.value_sum_get(i,k), engine.value_sq_sum_get(i,k)]
                   for k in keys} for i,keys in infos.items()}
    engine.equilibrium_pass_reach_weighted(tree['roots'], tree['perspective'], tree['weights'])
    errors = []
    for i, keys in infos.items():
        for k in keys:
            expected = result['partialRegrets'][i][k]
            errors += [abs(engine.last_regret_get(i,k)-expected),
                       abs(engine.regret_get(i,k)-max(0., before[i][k][0]+expected))]
            if i in roots:
                m = result['reconstructedRootMoments'][i][k]
                assert engine.visit_count_get(i,k) == before[i][k][1]+m[0]
                errors += [abs(engine.value_sum_get(i,k)-(before[i][k][2]+m[1])),
                           abs(engine.value_sq_sum_get(i,k)-(before[i][k][3]+m[2]))]
    assert max(errors, default=0.) < 2e-9, max(errors)
    return dict(passed=True, maxError=max(errors, default=0.), infosets=len(infos))


def contracts(seed):
    from benchmarks.misty_counterfactual_repair import checks as oracle
    rows = []
    for side in (False, True):
        for own in (0., .4, 1.):
            for opponent in (0., .25, 1.):
                for weight in (0., .8):
                    source = [oracle.toy(side,opponent,own,(1.,-1.),10),
                              oracle.toy(side,1.-opponent,own,(-.5,.75),11,True)]
                    eng, ids, infos = oracle.instantiate(source, seed+len(rows))
                    for info,p in ((10,opponent),(11,1.-opponent)):
                        for k,v in ((20,p),(21,1.-p)): eng.seed_regret(info,k,v)
                    for info in (30,31):
                        for k,v in ((30,own),(31,1.-own)): eng.seed_regret(info,k,v)
                    weights = [weight, 1.-weight]
                    checks = []
                    for _ in range(6):
                        pi = oracle.policy(eng, infos)
                        expected = oracle.exact_regrets(source,weights,side,pi,infos)
                        tree = snapshot(eng,ids,weights,side); result = analyse(tree)
                        for i,(_,keys) in infos.items():
                            for k in keys: oracle.close(result['partialRegrets'][i][k],expected[i][k])
                        checks.append(native_check(eng,tree,result))
                    rows.append(dict(side=side,own=own,opponent=opponent,weight=weight,
                                     native=checks,maxError=result['maxError']))
    assert len(rows) == 36
    extra = []
    for side in (False, True):
        for weights in ([0.,0.,0.],[.2,.8,.2]):
            source = [oracle.toy(side,.3,.4,(1.,-1.),10),oracle.toy(side,.7,.4,(-.5,.75),11)]
            eng,ids,infos = oracle.instantiate(source,seed+100+len(extra))
            expected = oracle.exact_regrets(source+[source[0]],weights,side,oracle.policy(eng,infos),infos)
            tree = snapshot(eng,ids+[ids[0]],weights,side);result = analyse(tree)
            for i,(_,keys) in infos.items():
                for k in keys:oracle.close(result['partialRegrets'][i][k],expected[i][k])
            extra.append(native_check(eng,tree,result))
    return dict(passed=True, cases=rows, repeatedAndZeroWeights=extra, independentTerminalOracle=True,
                ownZeroActionsRetained=True, zeroWeightRootValuesRetained=True)


def probe(plan, index, out):
    from benchmarks.misty_reachability.local import ROOT, save, sha
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_hidden_captor.integration import portable_read
    from benchmarks.misty_v1_opponents.decision_contract import audit_decision
    from benchmarks.misty_idle_budget.match import audit_idle
    manifest = json.loads((ROOT/plan['manifest']).read_text())
    configure(manifest['stockfish'], enabled=True)
    os.environ.update(FOW_EQ_SEED_ONCE='1',FOW_EQ_CF_REACH='1',FOW_INFORMATION_COST='0')
    import chess
    import fow_bounded as runtime
    from benchmarks.misty_idle_budget.policy import Controller
    ref = plan['cases'][index]; assert sha(ROOT/ref['path']) == ref['sha256']
    feature = json.loads((ROOT/ref['path']).read_text())
    c = Controller(feature['side']=='white', plan['privateSeed']+index)
    captured = []; original = runtime.EqProxy
    class Passive(original):
        def __getattr__(self, name):
            method = super().__getattr__(name)
            if name != 'equilibrium_pass_reach_weighted': return method
            def call(roots, side, weights):
                result = method(roots,side,weights)
                captured[:] = [self.engine,list(roots),side,list(weights)]
                return result
            return call
    try:
        for ply in range(feature['ply']+1):
            if str(ply-1) in feature['ownMoves']:
                c.own = chess.Move.from_uci(feature['ownMoves'][str(ply-1)])
            c.accept([feature['observations'][ply]])
        c.enum.advance(time.monotonic()+plan['preparationSeconds'])
        assert c.enum.native.finished() and not c.enum.native.stats()[4]
        assert c.enum.size == feature['expectedSize']
        with patch.object(runtime,'EqProxy',Passive), patch.object(Path,'read_text',portable_read):
            move,row = c.play([],180.,2.,plan['iterations'])
        save(out/'decision.json',row)
        assert move in c.history.legal_moves() and captured
        assert row['source'] in ('search','search_checkpoint') and row['iterations'] >= 1
        assert row['decisionSeconds'] <= row['budgetSeconds']+.1
        assert row['uci']['hardKills'] == row['uci']['restarts'] == 0
        audit_decision(row,c.history.current,feature['side']);audit_idle(row)
        engine,roots,side,weights = captured
        before_rng = repr(c.strategy._engine.rng.getstate())
        tree = snapshot(engine,roots,weights,side);save(out/'tree.json',tree)
        assert before_rng == repr(c.strategy._engine.rng.getstate())
        result = analyse(tree)
        result['nativeOracle'] = native_check(engine,tree,result)
        result.update(index=index,id=feature['id'],seed=plan['privateSeed']+index,
            iterations=row['iterations'],treeNodes=row['treeNodes'],roots=len(roots),
            currentWorlds=row['snapshot']['size'],components=c.strategy._engine.last_solution.component_ms,
            source=row['source'],privateHistoryOnly=True,preparationOutsideDecisionTimer=True,
            strengthEvidence=False,newGames=0)
        return result
    finally:
        c.close()
