"""Isolated import paths and a fixed-work decision; source versus release."""
import argparse
import json
import os
from pathlib import Path
import sys
import time


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--root', type=Path, required=True)
    p.add_argument('--source', type=Path, required=True)
    p.add_argument('--site', type=Path, required=True)
    p.add_argument('--stockfish', type=Path, required=True)
    p.add_argument('--case', type=Path, required=True)
    p.add_argument('--seed', type=int, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    assert sys.flags.isolated and sys.flags.no_site
    os.chdir('/tmp')
    sys.path[:0] = [str(a.root.resolve()), str(a.source.resolve()), str(a.site.resolve())]
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_idle_budget.policy import Controller
    import chess
    import fow_rust.fow_rust as native
    import fow_chess.cfr.gt_cfr as solver
    configure(a.stockfish.resolve(), enabled=True)
    case = json.loads(a.case.read_text())
    c = Controller(case['side'] == 'white', a.seed)
    try:
        for event in case['events'][:4]:
            if event['kind'] == 'own':
                c.own = chess.Move.from_uci(event['ownMove'])
            c.accept([event['observation']])
        c.enum.advance(time.monotonic()+10.)
        assert c.enum.native.finished() and c.enum.size > 32
        move, row = c.play([], 180., 2., fixed_iterations=8)
        assert row['source'] == 'search' and row['iterations'] == 8
        assert not row['error'] and not row['searchInterrupted'] and not row['guardIncomplete']
        assert row['decisionSeconds'] <= row['budgetSeconds']+.1
        assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
        assert move in c.history.legal_moves()
        assert row['idleBeliefBudget']['extraSlices'] == 0
        sol = c.strategy._engine.last_solution
        fingerprint = {k:row[k] for k in ['move','roots','iterations','treeNodes','endpoint',
            'digest','snapshot','commits','currentWorlds','policyAction','retainedCommitStage']}
        fingerprint.update(policy={m.uci():v for m,v in sol.strategy_at_root.items()},
            values=row['kingGuard']['values'], risks=row['kingGuard']['counts'],
            rng=repr(c.strategy._engine.rng.getstate()))
        a.output.write_text(json.dumps(dict(passed=True, fingerprint=fingerprint,
            identity=dict(native=native.__file__, solver=solver.__file__, controller=Controller.__module__),
            seconds=row['decisionSeconds'], strengthEvidence=False), indent=2)+'\n')
    finally:
        c.close()


if __name__ == '__main__':
    main()
