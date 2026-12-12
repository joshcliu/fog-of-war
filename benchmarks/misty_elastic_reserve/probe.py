"""Actual controller on sanitized recorded histories; no counterfactual games."""
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]


def run(plan, arm, index, out):
    from benchmarks.sketch5_parallel import save
    from benchmarks.misty_idle_budget import adapter as idle_adapter
    spec = plan['cases'][index]
    feature = json.loads((ROOT/spec['feature']).read_text())
    assert feature['privateInputsOnly'] and feature['color'] == spec['color']
    manifest = json.loads((ROOT/plan['manifest']).read_text())
    results = []

    def replay():
        from benchmarks.misty_resolve_throughout.configuration import configure
        configure(manifest['stockfish'], enabled=True)
        import chess
        import fow_bounded as runtime
        from benchmarks.misty_idle_budget import policy as idle
        from benchmarks.misty_v1_opponents.decision_contract import audit_decision
        from referee import FowBoard, observation, fow_moves
        side = feature['color'] == 'white'
        c = idle.Controller(side, spec['seed'])
        rows = []
        try:
            for ply, text in enumerate(feature['observations']):
                # Only recorded OWN moves enter the player's history. The probe's
                # counterfactual proposals never rewrite the recorded transcript.
                if str(ply-1) in feature['ownMoves']:
                    c.own = chess.Move.from_uci(feature['ownMoves'][str(ply-1)])
                c.accept([text])
                if (ply % 2 == 0) != side:
                    continue
                clock = feature['clocks'][str(ply)]
                legal = {m.uci() for m in c.history.legal_moves()}
                assert legal
                start = time.monotonic()
                move, row = c.play([], clock, feature['increment'])
                elapsed = time.monotonic()-start
                row['probeWallSeconds'] = elapsed
                row['recordedMoveNotFollowed'] = True
                # Preserve raw evidence before assertions, including failures.
                with (out/'turns.jsonl').open('a') as f:
                    f.write(json.dumps(row)+'\n')
                audit_decision(row, text, feature['color'])
                assert move.uci() in legal and row['ply'] == ply
                if row['error']:
                    # Ordinary cancellation is an observed outcome, not a
                    # reason to exclude the endpoint or substitute a trace.
                    allowed=('whole-turn ', 'commit guard deadline', 'bounded tree capacity',
                             'Stockfish turn deadline; stop requested',
                             'Stockfish drain deferred to next turn', 'Stockfish response deadline')
                    assert row['searchInterrupted'] and row['error'].startswith(allowed),row['error']
                assert row['budgetSeconds'] == runtime.budget(clock, feature['increment'])
                assert elapsed <= row['budgetSeconds']+.1
                assert c.enum.rescue_end is None and idle.SEARCH_RESERVE_SECONDS == 1.
                report = row['idleBeliefBudget']
                reserve = 1. if arm == 'parent' else .35
                assert report['searchReserveSeconds'] == reserve
                assert report['finalWorlds'] == row['currentWorlds']
                assert report['finalComplete'] == row['enumerationComplete']
                assert report['recovered'] == (report['initialWorlds'] == 0 and row['currentWorlds'] > 0)
                if report['extraSlices']:
                    assert report['initialWorlds'] == 0 and not report['initialComplete']
                    assert row['beliefSeconds'] <= row['budgetSeconds']-min(.15,.1*row['budgetSeconds'])-reserve+.1
                else:
                    assert not report['recovered'] and report['extraSeconds'] == 0
                assert c.strategy._engine._stockfish.fallback_count == 0
                assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
                assert row['treeNodes'] <= 8192 and len(row['roots']) <= 32
                for fen in row['roots']:
                    b = FowBoard(fen)
                    assert b.turn == side and observation(b, side) == text
                    assert {m.uci() for m in fow_moves(b)} == legal
                rows.append(row)
            results.append(dict(passed=True, id=spec['id'], arm=arm, seed=spec['seed'],
                decisions=len(rows), emergencies=sum(r['source']=='emergency' for r in rows),
                emptyCurrent=sum(r['currentWorlds']==0 for r in rows),
                completeEmpty=sum(r['currentWorlds']==0 and r['enumerationComplete'] for r in rows),
                privateInputsOnly=True, newGames=0, strengthEvidence=False,
                maximumDecisionSeconds=max(r['probeWallSeconds'] for r in rows)))
        finally:
            c.close()

    idle_adapter.main = replay
    runtime = out/'runtime.json'
    save(runtime, dict(arms=dict(combined=dict(build=plan['candidateBuild'], combined=True))))
    from benchmarks.misty_elastic_reserve import adapter
    sys.argv = [adapter.__file__, *(['--elastic-reserve'] if arm=='candidate' else []),
        '--correctness-plan',str(runtime),'--correctness-arm','combined',
        *plan['baseFlags'],'--seed',str(spec['seed']),'--stockfish',manifest['stockfish']]
    adapter.main()
    assert len(results) == 1
    save(out/'result.json',results[0])
