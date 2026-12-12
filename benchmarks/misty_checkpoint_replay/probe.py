"""Sequential private-history simulation, not a counterfactual strength game."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]


def checks(seed):
    import chess
    from referee import FowBoard, observation
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_deadline_contract.adapter import LedgerEnumerator
    from benchmarks.misty_checkpoint_replay.recovery import Archive, Recovery, Checkpoint
    side = True
    history = PrivateHistory(side)
    main = LedgerEnumerator(side, seed)
    archive = Archive(side, seed)
    b = FowBoard()
    history.accept(observation(b, side))
    for uci in ['e2e4', 'e7e5', 'g1f3', 'b8c6']:
        mover = b.turn
        move = chess.Move.from_uci(uci)
        b.push(move)
        obs = history.accept(observation(b, side))
        main.append(move if mover == side else None, obs)
    main.advance(time.monotonic()+1.)
    assert main.size and main.native.finished()
    exact = set(main.iter_positions())
    candidate = Recovery(side, seed, persistent=True)
    # Start at time zero: all intermediate histories must be checked.
    candidate.advance(main, archive, time.monotonic()+1.)
    assert candidate.ready(main)
    assert set(candidate.task.iter_positions()) <= exact
    # No stale board may be published when a new observation arrives.
    move = chess.Move.from_uci('f1b5'); b.push(move)
    main.append(move, history.accept(observation(b, side)))
    assert not candidate.ready(main)
    candidate.advance(main, archive, time.monotonic()+1.)
    assert candidate.ready(main)
    assert all(observation(FowBoard(f),side) == history.current for f in candidate.task.iter_positions())
    expired = Recovery(side, seed, persistent=True)
    result = expired.advance(main, archive, time.monotonic()-1)
    assert not result['ready'] and expired.task is None
    wrong = Archive(side, seed)
    wrong.entries = [Checkpoint(0, '0'*64, archive.entries[0].fens, 'exact')]
    try:
        Recovery(side, seed, persistent=True).advance(main, wrong, time.monotonic()+1)
    except ValueError:
        pass
    else:
        raise AssertionError('Accepted a forged history prefix')
    print(json.dumps(dict(passed=True, checks=['exact-prefix subset', 'new endpoint invalidates old output',
        'current observation agreement', 'expired work publishes nothing', 'foreign prefix rejected'],
        strengthEvidence=False)))


def simulate(case, seed, output):
    import chess, fow_rust
    from referee import FowBoard, observation, fow_moves
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_deadline_contract.adapter import LedgerEnumerator
    from benchmarks.misty_belief_rules_audit.redundancy import private_fixture
    from benchmarks.misty_checkpoint_replay.recovery import Archive, Recovery
    from benchmarks.misty_resilience.emergency import choose
    # The policy receives ONLY this sanitized projection. No full replay is
    # loaded by a tracker, scorer, archive, or recovery routine.
    wire, own = private_fixture(ROOT/case['replay'], case['color'])
    metrics = [json.loads(line) for line in (ROOT/case['metrics']).read_text().splitlines()]
    clocks = {row['ply']: row['inputClockSeconds'] for row in metrics}
    side = case['color'] == 'white'
    history = PrivateHistory(side)
    main = LedgerEnumerator(side, seed)
    archive = Archive(side, seed ^ 0x41524348)
    arms = {name: Recovery(side, seed ^ 0x5245504c, persistent=name=='persistent')
            for name in ('restart', 'persistent')}
    rows, evidence = [], []
    last = min(case['lastPly'], max(wire))
    for ply in range(last+1):
        obs = history.accept(wire[ply])
        if ply:
            mover = (ply % 2 == 1)
            main.append(chess.Move.from_uci(own[ply-1]) if mover == side else None, obs)
        if (ply % 2 == 0) != side:
            continue
        assert ply in clocks
        clock = clocks[ply]
        allowance = min(5., .8*2.+max(0.,clock-10.)/50., max(0.,clock-.05))
        start = time.monotonic()
        main.advance(start+min(1., .3*allowance))
        main_seconds = time.monotonic()-start
        archive_start = time.monotonic()
        captured = archive.capture(main)
        archive_seconds = time.monotonic()-archive_start
        legal = history.legal_moves()
        emergency_start = time.monotonic()
        move, emergency = choose(history, legal, end=emergency_start+.02)
        emergency_seconds = time.monotonic()-emergency_start
        remaining = allowance-main_seconds-archive_seconds-emergency_seconds-1.-.05
        limit = max(0., min(1., .2*allowance, remaining))
        row = dict(ply=ply, clock=clock, allowance=allowance, mainWorlds=main.size,
                   mainComplete=main.native.finished(), mainTruncated=main.native.stats()[4],
                   mainSeconds=main_seconds, checkpointSeconds=archive_seconds,
                   capturedCheckpoint=captured, checkpoints=len(archive.entries),
                   archivedWorlds=sum(len(c.fens) for c in archive.entries),
                   emergencySeconds=emergency_seconds, emergencyMove=move.uci(),
                   recoveryAllowance=limit, reservedSearchSeconds=1., arms={})
        assert move in legal and emergency['completed']
        for name in (('restart','persistent') if (ply//2)%2 else ('persistent','restart')):
            arm = arms[name]
            if main.size:
                arm.reset_episode()
                report = dict(ready=False,worlds=0,seconds=0.,inactive=True)
            else:
                report = arm.advance(main,archive,time.monotonic()+limit)
                assert report['seconds'] <= limit+.08, 'recovery exceeded allowance'
            row['arms'][name] = report
            simulated_cost = main_seconds+archive_seconds+emergency_seconds+report['seconds']+1.
            assert simulated_cost <= allowance+.08, 'total simulated turn cost exceeded allowance'
            report['simulatedTurnSeconds'] = simulated_cost
            if report['ready']:
                fens = arm.task.sample_root_fens(n=64, rng=__import__('random').Random(seed ^ ply))
                expected = {m.uci() for m in legal}
                for fen in fens:
                    board = FowBoard(fen)
                    assert observation(board,side)==wire[ply]
                    assert {m.uci() for m in fow_moves(board)} == expected
                # Offline branch audit: both alternatives see the same private
                # legal moves. No truth enters the model's risk computation.
                risk = fow_rust.king_risk_counts(fens,
                    [(m.from_square,m.to_square,m.promotion or 0) for m in legal],side,.05)
                evidence.append(dict(ply=ply,arm=name,origin=report['origin'],
                    endpoint=len(main.events),digest=main.digest,worlds=arm.task.size,
                    fens=fens,emergencyMove=move.uci(),
                    riskCounts={m.uci():list(v) for m,v in zip(legal,risk)} if risk is not None else None))
        rows.append(row)
        with (output/'turns.jsonl').open('a') as handle:
            handle.write(json.dumps(row)+'\n')
        print(json.dumps(dict(ply=ply,main=main.size,
            recoveries={k:v['worlds'] for k,v in row['arms'].items()})),flush=True)
    (output/'witnesses.json').write_text(json.dumps(evidence,indent=2)+'\n')
    summary = dict(passed=True,case=case,turns=len(rows),emptyMainTurns=sum(not r['mainWorlds'] for r in rows),
        arms={name:dict(recoveredTurns=sum(r['arms'][name]['ready'] for r in rows),
            resumedRecoveredTurns=sum(r['arms'][name]['ready'] and r['arms'][name].get('resumed',False) for r in rows),
            seconds=sum(r['arms'][name]['seconds'] for r in rows),
            recoveryPlies=[r['ply'] for r in rows if r['arms'][name]['ready']]) for name in arms},
        maxCheckpointSeconds=max(r['checkpointSeconds'] for r in rows),
        maxArchivedWorlds=max(r['archivedWorlds'] for r in rows),
        limitation='Recorded own actions and clocks; one second reserved but not executed for search. Independent Mac run; no strength or counterfactual win claim.',
        integrityPassed=True,strengthEvidence=False)
    print(json.dumps(summary),flush=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('--checks',action='store_true')
    p.add_argument('--seed',type=int,required=True);p.add_argument('--case',type=Path)
    p.add_argument('--output',type=Path);a=p.parse_args()
    if a.checks:checks(a.seed)
    else:simulate(json.loads(a.case.read_text()),a.seed,a.output)


if __name__=='__main__': main()
