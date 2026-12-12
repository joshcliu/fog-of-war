"""Native contracts and private-history searches in fresh isolated processes."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/'vendor/mit-starter')]


def save(path, data):
    path.write_text(json.dumps(data,indent=2)+'\n')


def setup(plan, arm):
    if arm == 'parent':
        sys.path.insert(0,str(ROOT/plan['source']/'src'))
    else:
        build = ROOT/plan['arms'][arm]['build']
        sys.path[:0] = [str(build/'native'),str(build/'source/src')]
    import fow_rust.fow_rust as native
    import fow_chess.cfr.gt_cfr as solver
    return dict(native=str(native.__file__),nativeSha256=hashlib.sha256(Path(native.__file__).read_bytes()).hexdigest(),
                solver=str(solver.__file__),solverSha256=hashlib.sha256(Path(solver.__file__).read_bytes()).hexdigest())


def private(plan, arm, enabled, index, seed, out):
    import chess
    import fow_bounded
    from referee import FowBoard, fow_moves, observation
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_idle_budget.policy import Controller, IdleBudgetEnumerator
    from benchmarks.misty_v1_opponents.decision_contract import audit_decision
    from benchmarks.misty_idle_budget.match import audit_idle
    manifest = json.loads((ROOT/plan['manifest']).read_text())
    configure(Path(manifest['stockfish']),enabled=True)
    if enabled:
        os.environ['FOW_EQ_SEED_ONCE']='1'
        if plan['arms'][arm]['combined']:os.environ['FOW_EQ_CF_REACH']='1'
    feature = json.loads((ROOT/plan['cases'][index]).read_text())
    assert feature['privateInputsOnly'] and feature['color']=='black'
    original = fow_bounded.EqProxy
    events = []
    def state(engine,info,keys):
        return dict(policy=engine.current_strategy(info,keys),stats=[[
            engine.regret_get(info,k),engine.last_regret_get(info,k),engine.last_strategy_get(info,k),
            engine.visit_count_get(info,k),engine.value_sum_get(info,k),engine.value_sq_sum_get(info,k)]
            for k in keys])
    class Observed(original):
        def __getattr__(self,name):
            call = super().__getattr__(name)
            if name != 'seed_expansion': return call
            def seed_expansion(*args,**kwargs):
                info = self.engine.node_infoset(args[0]); keys,_ = self.engine.node_children(args[0])
                before = state(self.engine,info,keys)
                answer = call(*args,**kwargs)
                after = state(self.engine,info,keys)
                visited = any(a[3]>0 for a in before['stats'])
                changed = before != after
                if enabled and visited: assert not changed,'Learned state was overwritten'
                events.append(dict(info=info,visited=visited,changed=changed))
                return answer
            return seed_expansion
    fow_bounded.EqProxy=Observed
    c = Controller(False,seed)
    try:
        for ply,text in enumerate(feature['observations']):
            if str(ply-1) in feature['ownMoves']:c.own=chess.Move.from_uci(feature['ownMoves'][str(ply-1)])
            c.accept([text])
        assert c.enum.digest == feature['originSnapshot']['digest']
        legal = sorted(m.uci() for m in c.history.legal_moves())
        for fen in feature['roots']:
            b=FowBoard(fen)
            assert observation(b,False)==c.history.current
            assert sorted(m.uci() for m in fow_moves(b))==legal
        c.enum=IdleBudgetEnumerator(False,seed,initial_fens=feature['roots'])
        c.strategy._engine.enumerator=c.enum;c.enum.advance(time.monotonic()+.1)
        assert c.enum.native.finished() and c.enum.size==len(feature['roots'])
        move,row=c.play([],180.,2.,fixed_iterations=plan['privateIterations'])
        save(out/'decision.json',row);save(out/'events.json',events)
        assert row['source']=='search' and not row['error'] and not row['searchInterrupted']
        assert row['iterations']==plan['privateIterations'] and not row['guardIncomplete']
        assert row['uci']['restarts']==row['uci']['hardKills']==0
        assert row['currentWorlds']==len(feature['roots']) and set(row['roots'])==set(feature['roots'])
        assert move.uci() in legal and row['decisionSeconds']<=row['budgetSeconds']+.1
        audit_decision(row,c.history.current,'black');audit_idle(row)
        sol=c.strategy._engine.last_solution
        fingerprint={k:row[k] for k in ('move','roots','iterations','treeNodes','endpoint','digest','snapshot','commits')}
        fingerprint.update(policy={m.uci():v for m,v in sol.strategy_at_root.items()},
            rng=repr(c.strategy._engine.rng.getstate()),risk=row['kingGuard']['counts'],values=row['kingGuard']['values'])
        return dict(passed=True,fingerprint=fingerprint,visitedSeedCalls=sum(e['visited'] for e in events),
            visitedStateChanges=sum(e['visited'] and e['changed'] for e in events),
            decisionSeconds=row['decisionSeconds'],privateInputsOnly=True,strengthEvidence=False)
    finally:
        c.close();fow_bounded.EqProxy=original


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--arm',choices=('parent','seed','combined'),required=True)
    p.add_argument('--kind',choices=('native-parity','contracts','oracle','partition','private'),required=True)
    p.add_argument('--enabled',action='store_true');p.add_argument('--index',type=int,default=0)
    p.add_argument('--seed',type=int,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args();plan=json.loads(a.plan.read_text());identity=setup(plan,a.arm)
    from benchmarks.misty_counterfactual_repair import checks as reach
    if a.kind=='native-parity':result=reach.parity(a.seed)
    elif a.kind=='contracts':
        from benchmarks.misty_seed_once.checks import run
        result=run(a.seed)
    elif a.kind=='oracle':result=reach.native_oracle_checks(a.seed)
    elif a.kind=='partition':
        from benchmarks.misty_castling_key.checks import run
        result=run(a.seed)
    else:result=private(plan,a.arm,a.enabled,a.index,a.seed,a.output)
    result.update(identity=identity,arm=a.arm,enabled=a.enabled)
    save(a.output/'result.json',result)


if __name__=='__main__':main()
