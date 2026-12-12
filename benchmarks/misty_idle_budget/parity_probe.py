"""Whole-controller fixed-work comparison on a complete healthy belief."""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--arm', choices=('parent','off','on'), required=True)
    parser.add_argument('--case',type=Path,required=True)
    parser.add_argument('--seed',type=int,required=True)
    parser.add_argument('--stockfish',required=True)
    args = parser.parse_args()
    from benchmarks.misty_resolve_throughout.configuration import configure
    configure(args.stockfish, enabled=True)
    from benchmarks.misty_deadline_contract.adapter import Controller as Parent
    if args.arm == 'on':
        from benchmarks.misty_idle_budget.policy import Controller
    elif args.arm == 'off':
        # The actual flag-off exec target/arguments passed the preceding test.
        # Exercise that unchanged parent with the candidate module importable.
        from benchmarks.misty_idle_budget.policy import ParentController as Controller
        assert Controller is Parent
    else:
        Controller = Parent
    import chess
    from benchmarks.misty_v1_opponents.decision_contract import audit_decision
    case = json.loads(args.case.read_text())
    startup = time.monotonic()
    controller = Controller(case['side'] == 'white', args.seed)
    assert time.monotonic()-startup < 13., 'Controller initialization exceeded existing allowance'
    try:
        for event in case['events'][:4]:
            if event['kind'] == 'own':
                controller.own = chess.Move.from_uci(event['ownMove'])
            controller.accept([event['observation']])
        controller.enum.advance(time.monotonic()+10.)
        assert controller.enum.native.finished() and controller.enum.size > 32
        move, row = controller.play([],180.,2.,fixed_iterations=8)
        assert move in controller.history.legal_moves()
        assert row['source'] == 'search' and row['iterations'] == 8
        assert not row['searchInterrupted'] and not row['error'] and not row['guardIncomplete']
        assert row['virtualBytes'] < 6*1024**3
        assert row['decisionSeconds'] <= row['budgetSeconds']+.1
        audit_decision(row, controller.history.current, case['side'])
        if args.arm == 'on':
            assert row['idleBeliefBudget']['initialWorlds'] > 0
            assert row['idleBeliefBudget']['extraSlices'] == 0
            assert controller.enum.rescue_end is None
        engine = controller.strategy._engine
        solution = engine.last_solution
        fingerprint = dict(move=move.uci(), roots=row['roots'], iterations=row['iterations'],
            policy={m.uci():p for m,p in solution.strategy_at_root.items()},
            treeNodes=row['treeNodes'], rng=repr(engine.rng.getstate()),
            riskCounts=row['kingGuard']['counts'],riskValues=row['kingGuard']['values'],
            retainedStage=row['retainedCommitStage'], policyAction=row['policyAction'],
            endpoint=row['endpoint'],digest=row['digest'],currentWorlds=row['currentWorlds'])
        print(json.dumps(dict(arm=args.arm, passed=True, fingerprint=fingerprint,
                             decision=row),sort_keys=True),flush=True)
    finally:
        controller.close()


if __name__ == '__main__': main()
