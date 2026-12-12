"""Fixed-work parity and resolving-objective readout on private development roots."""
import argparse
from contextlib import nullcontext
import json
import math
from pathlib import Path
import statistics
import sys
import time
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def read(path):
    return json.loads(Path(path).read_text())


def probe(plan, index, enabled, out):
    runtime = read(ROOT/plan['manifest'])
    sys.path.insert(0, str(ROOT/plan['source']/'src'))
    import chess
    import fow_rust.fow_rust as native
    from fow_chess.rules import ChessRules
    from referee import FowBoard, fow_moves, observation
    from benchmarks.misty_idle_budget.policy import Controller, IdleBudgetEnumerator
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_hidden_captor.integration import portable_read
    from benchmarks.misty_objective_trace.observe import observe
    assert runtime['nativeModuleHashes'][str(Path(native.__file__).resolve())] == sha(native.__file__)
    configure(runtime['stockfish'], enabled=True)
    feature = read(ROOT/plan['cases'][index])
    assert feature['privateInputsOnly'] and feature['color'] == 'black'
    seed = plan['seed']+index
    c = Controller(False, seed)
    try:
        for ply, text in enumerate(feature['observations']):
            if str(ply-1) in feature['ownMoves']:
                c.own = chess.Move.from_uci(feature['ownMoves'][str(ply-1)])
            c.accept([text])
        assert c.enum.digest == feature['originSnapshot']['digest']
        legal = sorted(m.uci() for m in c.history.legal_moves())
        for fen in feature['roots']:
            board = FowBoard(fen)
            assert not board.turn and observation(board, False) == c.history.current
            assert sorted(m.uci() for m in fow_moves(board)) == legal
        c.enum = IdleBudgetEnumerator(False, seed, initial_fens=feature['roots'])
        c.strategy._engine.enumerator = c.enum
        c.enum.advance(time.monotonic()+.1)
        assert c.enum.native.finished() and c.enum.size == len(set(feature['roots']))
        with observe(plan['iterations']) if enabled else nullcontext(None) as trace:
            with patch.object(Path, 'read_text', portable_read):
                move, row = c.play([], 180., 2., fixed_iterations=plan['iterations'])
        save(out/'decision.json', row)
        assert row['source'] == 'search' and not row['error'] and not row['searchInterrupted']
        assert row['iterations'] == plan['iterations'] and not row['guardIncomplete']
        assert row['decisionSeconds'] <= row['budgetSeconds']+.1
        assert row['uci']['hardKills'] == row['uci']['restarts'] == 0
        assert set(row['roots']) == set(feature['roots']) and move.uci() in legal
        sol = c.strategy._engine.last_solution
        fingerprint = {k:row[k] for k in ('move', 'roots', 'iterations', 'treeNodes', 'snapshot', 'commits')}
        fingerprint.update(policy={m.uci():v for m,v in sol.strategy_at_root.items()},
                           values=row['kingGuard']['values'], risks=row['kingGuard']['counts'],
                           rng=repr(c.strategy._engine.rng.getstate()))
        save(out/'fingerprint.json', fingerprint)
        if trace is not None:
            assert trace['passes'] == plan['iterations'] and trace['last'] is not None
            assert len(trace['gadgets']) == 1 and trace['readoutSeconds'] <= plan['maxReadoutSeconds']
            last = trace['last']; gadget = trace['gadgets'][0]; rules = ChessRules()
            worlds = [{rules.decode_action_key(k).uci():v for k,v in pairs}
                      for pairs in last['beforeWorldValues']]
            weights = last['weights']; assert len(weights) == len(worlds) == len(row['roots'])
            assert all(math.isfinite(w) and w >= 0 for w in weights)
            actions = sorted(set.intersection(*(set(w) for w in worlds)))
            assert set(legal) <= set(actions)
            uniform = {a:statistics.mean(w[a] for w in worlds) for a in actions}
            weighted = ({a:sum(weight*w[a] for weight,w in zip(weights,worlds))/sum(weights) for a in actions}
                        if sum(weights) > 0 else {})
            save(out/'trace.json', dict(
                method=last['method'], passes=trace['passes'], readoutSeconds=trace['readoutSeconds'],
                rootFens=row['roots'], rootIds=last['rootIds'], lastPassWeights=weights,
                initialExitGifts=list(gadget._gift), initialAlpha=list(gadget._alpha),
                finalFollowProbabilities=gadget.follow_probs(), finalResolveWeights=gadget.world_weights(),
                finalGadgetSafe=gadget.is_safe(),
                beforeLastPassPolicy={rules.decode_action_key(k).uci():p for k,p in last['beforePolicy']},
                beforeLastPassWorldValues=worlds, beforeLastPassUniformMeans=uniform,
                beforeLastPassWeightedMeans=weighted, returnedPolicy=fingerprint['policy'],
                returnedHistoricalValueMeans=fingerprint['values'], decision=move.uci(),
                privateInputsOnly=True, originalTimedTrajectoryReproduced=False,
                initialBlueprint='Fresh controller; historical carryover blueprint was not recorded and is not reconstructed.',
                support='Recorded private roots rerooted as diagnostic support; not the original complete main belief.',
                limitations='Readout is immediately before the last weighted pass; final expansion may follow it. '
                            'Weighted action means describe that current tree profile, not final regrets or calibrated win probability.'))
        return dict(passed=True, case=plan['cases'][index], enabled=enabled, roots=len(row['roots']),
                    iterations=row['iterations'], decisionSeconds=row['decisionSeconds'],
                    nativeSha256=sha(native.__file__), privateInputsOnly=True, strengthEvidence=False)
    finally:
        c.close()


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--index', type=int)
    p.add_argument('--enabled', action='store_true')
    p.add_argument('--output', type=Path)
    args = p.parse_args(); plan = read(args.plan)
    if args.index is not None:
        save(args.output/'result.json', probe(plan, args.index, args.enabled, args.output))
        return
    with locked_job(args.plan) as job:
        cases = []
        for index in range(len(plan['cases'])):
            folders = []
            for enabled in (False, True):
                label = f'{index}-'+('trace' if enabled else 'control')
                command = [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve(),
                           '--index', index, '--output', job.out/label]
                if enabled: command.append('--enabled')
                folders.append(job.run(label, command, plan['caseSeconds']))
            assert read(folders[0]/'fingerprint.json') == read(folders[1]/'fingerprint.json'), 'Tracing changed fixed work'
            trace = read(folders[1]/'trace.json')
            cases.append(dict(index=index, parityPassed=True, move=trace['decision'],
                              uniformBest=max(trace['beforeLastPassUniformMeans'],key=trace['beforeLastPassUniformMeans'].get),
                              weightedBest=(max(trace['beforeLastPassWeightedMeans'],key=trace['beforeLastPassWeightedMeans'].get)
                                            if trace['beforeLastPassWeightedMeans'] else None),
                              distinctWeightValues=len(set(trace['lastPassWeights'])),
                              weightSum=sum(trace['lastPassWeights']), finalGadgetSafe=trace['finalGadgetSafe']))
        save(job.out/'gate.json', dict(passed=True, cases=cases, privateInputsOnly=True,
                                      strengthEvidence=False, playingControllerChanged=False,
                                      continuation='Use traces to interpret objectives; no strength launch or value-based guard is admitted.'))


if __name__ == '__main__':
    main()
