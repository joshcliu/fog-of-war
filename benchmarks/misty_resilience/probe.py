"""Full controller integration on private input, with labelled fault injection."""
import argparse
import json
from pathlib import Path
import sys
import time
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))


def main():
    p=argparse.ArgumentParser();p.add_argument('--arm',required=True,
        choices=('parent','off','emergency','guard','shadow','combined'))
    p.add_argument('--mode',choices=('normal','empty-main','deadline'),required=True)
    p.add_argument('--case',type=Path,required=True);p.add_argument('--seed',type=int,required=True)
    p.add_argument('--stockfish',required=True)
    a=p.parse_args()
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(a.stockfish,enabled=True)
    import chess, fow_bounded as runtime, fow_rust
    from benchmarks.misty_resilience.controller import Controller
    from benchmarks.misty_idle_budget.policy import Controller as Parent
    case=json.loads(a.case.read_text())
    opts=dict(private_emergency=a.arm in ('emergency','combined'),
              evidence_guard=a.arm in ('guard','combined'),shadow_belief=a.arm=='shadow')
    c=Parent(case['side']=='white',a.seed) if a.arm=='parent' else Controller(case['side']=='white',a.seed,**opts)
    try:
        for event in case['events'][:4]:
            if event['kind']=='own':c.own=chess.Move.from_uci(event['ownMove'])
            c.accept([event['observation']])
        c.enum.advance(time.monotonic()+3.)
        assert c.enum.native.finished() and c.enum.size==302
        initial=dict(endpoint=len(c.enum.events),digest=c.enum.digest,private=c.history.current)
        if a.mode=='empty-main':
            assert opts['shadow_belief']
            # Fault injection only; the backup receives genuine private history.
            c.enum.native=fow_rust.BoundedBelief([],c.side,262144,a.seed)
            for event in c.enum.events:c.enum.native.append(*event)
        original_checkpoint=runtime.checkpoint
        def checkpoint(solution):
            original_checkpoint(solution)
            if a.mode=='deadline' and solution.iterations>=64:
                runtime.CURRENT.search_deadline=time.monotonic()-.001
        # Parent telemetry reads Linux /proc unconditionally. A zero is an
        # explicitly unavailable VM measurement, not a memory pass; the runner
        # separately monitors actual process-tree RSS on macOS.
        read_text=Path.read_text
        def portable(path,*args,**kwargs):
            return '0' if sys.platform=='darwin' and str(path)=='/proc/self/statm' else read_text(path,*args,**kwargs)
        with patch.object(runtime,'checkpoint',checkpoint),patch.object(Path,'read_text',portable):
            move,row=c.play([],180.,2.,fixed_iterations=4096 if a.mode=='deadline' else 8)
        assert move in c.history.legal_moves()
        assert row['decisionSeconds']<=row['budgetSeconds']+.1
        assert row['endpoint']==initial['endpoint'] and row['digest']==initial['digest']
        if a.mode=='empty-main':
            assert row['mainBelief']['worlds']==0 and row['selectedBelief']=='shadow'
            assert row['currentWorlds']>0 and row['source'] in ('search','search_checkpoint')
        if a.mode=='deadline':
            assert row['searchInterrupted'] and row['iterations']==64
            assert row['source'] in ('search','search_checkpoint') and c.decision is not None
        assert row['source'] in ('search','search_checkpoint')
        from benchmarks.misty_v1_opponents.decision_contract import audit_decision
        audit_decision(row,c.history.current,case['side'])
        sol=c.strategy._engine.last_solution
        fingerprint=dict(move=move.uci(),roots=row['roots'],iterations=row['iterations'],
            policy={m.uci():v for m,v in sol.strategy_at_root.items()},treeNodes=row['treeNodes'],
            risk=row['kingGuard']['counts'],values=row['kingGuard']['values'],
            rng=repr(c.strategy._engine.rng.getstate()))
        print(json.dumps(dict(passed=True,arm=a.arm,mode=a.mode,initial=initial,
            decision=row,fingerprint=fingerprint,strengthEvidence=False,
            faultInjection=a.mode!='normal',virtualMemoryValidated=False)),flush=True)
    finally:c.close()


if __name__=='__main__':main()
