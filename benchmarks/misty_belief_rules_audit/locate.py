"""Locate support loss in one completed private history, without playing a bot.

The bounded enumerator starts at the public initial position. Only observations
and that player's own recorded moves enter it. Referee truth is compared after
each completed update, exclusively as a postgame membership label.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks')]
from compute_slot import compute_slot
from run_depth_eval import verify_files


def read(path):
    return json.loads(path.read_text())


def save(path, value):
    with path.open('x') as handle:
        json.dump(value, handle, indent=2)
        handle.write('\n')


def completed_absent(job):
    state = read(ROOT/'results/remote-jobs'/job/'state.json')
    assert state['status'] == 'completed' and state['exitCode'] == 0
    process = Path('/proc')/str(state['pid'])/'cmdline'
    assert not process.exists() or job.encode() not in process.read_bytes()


def locate(plan, out, deadline):
    import chess
    from referee import FowBoard, make_frame, position_key
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_deadline_contract.adapter import LedgerEnumerator

    folder = ROOT/plan['game']
    game = read(folder/'summary.json')['games'][0]
    assert (game['opponent'], game['seed'], game['color']) == ('parent', 1643105, 'white')
    assert not game['failure'] and read(folder/'audit.json')['passed']
    replay = read(folder/game['replay'])
    assert not replay.get('failedSide') and not replay['protocol'].get('truncated')
    original = {r['ply']: r for r in game['metrics'] if r['ply'] <= plan['lastPly']}
    assert set(original) == set(range(0, plan['lastPly']+1, 2))
    assert all(r['enumerationComplete'] and r['droppedContinuations'] == 0
               for r in original.values())
    frames = replay['frames']
    # Require the actual delivered private wire values, not a re-created view.
    wire = {}
    for event in replay['protocol']['events']:
        text = event['text']
        if (event['direction'] == 'input' and event['side'] == 'white'
                and len(text) == 64 and set(text) <= set('?-PNBRQKpnbrqk')):
            ply = event['ply']
            assert ply not in wire and text == frames[ply]['white']
            wire[ply] = text
    assert set(range(plan['lastPly']+1)) <= set(wire)
    history = PrivateHistory(chess.WHITE)
    enumerator = LedgerEnumerator(chess.WHITE, game['seed'])
    truth = FowBoard()  # Auditor only; never an enumerator seed or observation.
    rows = []
    for ply in range(plan['lastPly']+1):
        assert time.monotonic() < deadline, 'Registered locator budget exhausted'
        if ply:
            truth.push(truth.parse_uci(frames[ply]['move']))
        assert make_frame(truth, frames[ply]['clocks'], frames[ply]['move']) == frames[ply]
        observation = history.accept(wire[ply])
        if ply:
            if ply % 2:  # White's previously recorded own action.
                enumerator.update_own_move(chess.Move.from_uci(frames[ply]['move']), observation)
            else:
                enumerator.update_opp_move(observation)
        if ply % 2:
            continue  # Same observation queue boundary as the actual player.
        started = time.monotonic()
        enumerator.advance(min(deadline, started+plan['resources']['maximumSecondsPerUpdate']))
        stats = enumerator.native.stats()
        scheduling = enumerator.native.scheduling_stats()
        expected = original[ply]
        assert stats[3] and stats[0] == 0 and scheduling[2] == 0, 'Unfinished/pruned-input replay'
        assert stats[1] == expected['currentWorlds'] and stats[4] == expected['truncated']
        assert enumerator.digest == expected['digest'] and len(enumerator.events) == expected['endpoint']
        update_seconds = time.monotonic()-started
        # Query truth only AFTER the private-only update is completed. It has no
        # influence on which worlds survive or on any move (none is chosen).
        target = position_key(truth)
        matches = 0
        remaining_roots = set(expected['roots'])
        support_hash = hashlib.sha256()
        for start in range(0, enumerator.size, 4096):
            assert time.monotonic() < deadline, 'Membership audit budget exhausted'
            fens = enumerator.native.get_by_index(list(range(start, min(start+4096, enumerator.size))))
            for fen in fens:
                support_hash.update(fen.encode()+b'\n')
                remaining_roots.discard(fen)
                matches += position_key(FowBoard(fen)) == target
        assert not remaining_roots, 'Recorded search roots absent from reproduced support'
        row = dict(ply=ply, currentWorlds=enumerator.size, originalCountMatched=True,
                   enumerationComplete=True, droppedContinuations=0, truncated=stats[4],
                   actualPositionMatches=matches, actualPositionRetained=matches > 0,
                   originalRootsMatched=True, completeSupportSha256=support_hash.hexdigest(),
                   updateSeconds=update_seconds, auditedSeconds=time.monotonic()-started,
                   transitions=stats[6], completedEndpoints=stats[7])
        save(out/f'ply-{ply:03}.json', row)
        rows.append(row)
    assert rows[0]['actualPositionRetained']
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = read(args.plan)
    assert plan['status'] == 'registered' and sys.platform == 'linux'
    out = ROOT/plan['output']
    assert out.resolve().is_relative_to(ROOT/'results') and not out.exists()
    with compute_slot(plan['id']):
        verify_files(plan)
        for job in plan['afterJobs']:
            completed_absent(job)
        rules = read(ROOT/plan['rulesAudit']/'summary.json')
        assert rules['passed'] and rules['mismatches'] == 0 and len(rules['games']) == 44
        manifest = read(ROOT/plan['manifest'])
        assert Path(sys.executable).resolve() == Path(manifest['python']).resolve()
        identity = read(ROOT/plan['frozenIdentity'])
        verify_files(manifest)
        verify_files(dict(expectedFilesSha256=identity['candidateFiles']))
        out.mkdir(parents=True, exist_ok=False)
        report = dict(passed=False, createdAt=datetime.now(timezone.utc).isoformat(),
                      candidateChanged=False, gamesPlayed=0, stockfishLaunched=False,
                      moveDecisions=0, sourcePlan=str(args.plan),
                      scope='One previously inspected development history; exact completed private-only updates')
        deadline = time.monotonic()+plan['resources']['maximumRuntimeSeconds']
        os.environ.update(RAYON_NUM_THREADS='4', OPENBLAS_NUM_THREADS='1', MALLOC_ARENA_MAX='2')
        sys.path[:0] = [manifest['source']+'/src', str(ROOT/'vendor/mit-starter')]
        try:
            rows = locate(plan, out, deadline)
            missing = [r['ply'] for r in rows if not r['actualPositionRetained']]
            truncated = [r['ply'] for r in rows if r['truncated']]
            first_missing = missing[0] if missing else None
            first_truncated = truncated[0] if truncated else None
            verify_files(plan)
            verify_files(manifest)
            verify_files(dict(expectedFilesSha256=identity['candidateFiles']))
            report.update(passed=True, rows=rows, firstMissingPly=first_missing,
                          firstTruncatedPly=first_truncated,
                          retentionHypothesisSupported=(first_missing == first_truncated == 20),
                          limitations=[
                              'This is a selected development case, not an estimate of game strength or failure prevalence.',
                              'Offline updates can run up to10seconds to reach completion; this is not a timing comparison or changed bot budget.',
                              'Matching complete counts, digests and all recorded roots validates reproduction but does not provide a saved original full-support hash.',
                              'A result differing from loss at the cap event is reported unchanged; no seed reroll or threshold adjustment.',
                              'No alternative retention policy, reconstruction, recovery or move choice is tested.'])
        except BaseException as error:
            report['error'] = repr(error)
            raise
        finally:
            report['completedAt'] = datetime.now(timezone.utc).isoformat()
            save(out/'summary.json', report)


if __name__ == '__main__':
    main()
