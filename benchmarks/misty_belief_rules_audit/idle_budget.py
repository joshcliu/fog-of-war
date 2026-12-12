"""Probe continuation of an empty unfinished belief within its turn allowance.

Uses fixed recorded private histories and own actions, no referee truth or new
decisions. The probe continues the very same diagnostic cursor after its normal
allowance; it does not claim to reconstruct the original timed process exactly.
"""
import argparse
from datetime import datetime, timezone
import json
import math
import os
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks')]
from compute_slot import compute_slot
from run_depth_eval import verify_files
from benchmarks.misty_belief_rules_audit.locate import completed_absent, read, save
from benchmarks.misty_belief_rules_audit.redundancy import private_fixture


def snapshot(enumerator):
    stats = enumerator.native.stats()
    return dict(currentWorlds=stats[1], pending=stats[0], complete=stats[3],
                truncated=stats[4], generation=stats[5], transitions=stats[6],
                completedEndpoints=stats[7],
                droppedContinuations=enumerator.native.scheduling_stats()[2],
                endpoint=len(enumerator.events), digest=enumerator.digest)


def probe(case, plan, out, deadline):
    import chess
    from referee import FowBoard, observation
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_deadline_contract.adapter import LedgerEnumerator

    folder = ROOT/case['game']
    game = read(folder/'summary.json')['games'][0]
    assert (game['opponent'], game['seed'], game['color']) == (case['opponent'], case['seed'], case['color'])
    assert not game['failure'] and read(folder/'audit.json')['passed']
    wire, own = private_fixture(folder/game['replay'], case['color'])
    original = {r['ply']:r for r in game['metrics']}
    target = original[case['targetPly']]
    assert target['source'] == 'emergency' and not target['enumerationComplete'] and not target['currentWorlds']
    assert not any(r['source'] == 'emergency' and not r['enumerationComplete'] and not r['currentWorlds']
                   for p,r in original.items() if p < case['targetPly'])
    side = case['color'] == 'white'
    history = PrivateHistory(side)
    enum = LedgerEnumerator(side, game['seed'])
    rows, queued = [], []
    for ply in range(case['targetPly']+1):
        assert time.monotonic() < deadline, 'Registered replay runtime exhausted'
        queued.append((ply, wire[ply]))
        if (ply % 2 == 0) != side:
            continue
        start = time.monotonic()
        for observed_ply, text in queued:
            obs = history.accept(text)
            if observed_ply:
                if (observed_ply % 2 == 1) == side:
                    enum.update_own_move(chess.Move.from_uci(own[observed_ply-1]), obs)
                else:
                    enum.update_opp_move(obs)
        queued.clear()
        recorded = original[ply]
        assert enum.digest == recorded['digest'] and len(enum.events) == recorded['endpoint']
        allowance = recorded['budgetSeconds']
        assert 0 < allowance <= 5.
        regular = min(1., .30*allowance)
        enum.advance(min(deadline, start+regular))
        before = snapshot(enum)
        baseline_seconds = time.monotonic()-start
        assert baseline_seconds <= regular+plan['maximumOvershootSeconds'], 'Baseline exceeded diagnostic timing gate'
        row = dict(ply=ply, allowanceSeconds=allowance, baselineAllowanceSeconds=regular,
                   baselineSeconds=baseline_seconds, baseline=before)
        if ply == case['targetPly']:
            reproduced = before['currentWorlds'] == 0 and not before['complete']
            reserve = min(.15, .10*allowance)
            # Same overall allowance. Leave one second for search and the
            # existing commit reserve; do not spend the entire remaining clock.
            end = min(deadline, start+allowance-reserve-plan['searchReserveSeconds'])
            extension_start = time.monotonic()
            extension_slices = 0
            while reproduced and not enum.size and not enum.native.finished() and time.monotonic() < end:
                enum.advance(min(end, time.monotonic()+.005))
                extension_slices += 1
            after = snapshot(enum)
            elapsed = time.monotonic()-start
            extension_seconds = time.monotonic()-extension_start
            if extension_slices:
                assert elapsed <= allowance-reserve-plan['searchReserveSeconds']+plan['maximumOvershootSeconds']
            assert after['endpoint'] == before['endpoint'] and after['digest'] == before['digest']
            assert after['transitions'] >= before['transitions']
            recovered = reproduced and after['currentWorlds'] > 0
            # Audit generated worlds, not the referee's actual hidden state.
            # Sampling is only for consistency checks, never a move decision.
            checked = 0
            if recovered:
                enum.validate(enum.snapshot)
                n = enum.size
                indices = sorted({i*(n-1)//max(1,min(32,n)-1) for i in range(min(32,n))})
                for fen in enum.native.get_by_index(indices):
                    assert observation(FowBoard(fen), side) == wire[ply], 'Recovered world violates current private observation'
                    checked += 1
            row.update(reproducedUnfinishedEmpty=reproduced, extensionSlices=extension_slices,
                       extensionSeconds=extension_seconds,
                       elapsedBeforeAuditSeconds=elapsed, rescued=recovered, after=after,
                       checkedRecoveredWorlds=checked, searchReserveSeconds=plan['searchReserveSeconds'],
                       commitReserveSeconds=reserve)
        rows.append(row)
        save(out/f"{case['id']}-ply-{ply:03}.json", row)
    assert rows[-1]['ply'] == case['targetPly'] and not queued
    result = dict(id=case['id'], targetPly=case['targetPly'], game=case['game'],
                  decisionEndpoints=len(rows), reproducedUnfinishedEmpty=rows[-1]['reproducedUnfinishedEmpty'],
                  rescued=rows[-1]['rescued'], target=rows[-1], candidateChanged=False)
    save(out/(case['id']+'.json'), result)
    return result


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
        manifest = read(ROOT/plan['manifest'])
        identity = read(ROOT/plan['frozenIdentity'])
        assert Path(sys.executable).resolve() == Path(manifest['python']).resolve()
        verify_files(manifest)
        verify_files(dict(expectedFilesSha256=identity['candidateFiles']))
        os.environ.update(RAYON_NUM_THREADS='4', OPENBLAS_NUM_THREADS='1', MALLOC_ARENA_MAX='2')
        sys.path[:0] = [manifest['source']+'/src', str(ROOT/'vendor/mit-starter')]
        out.mkdir(parents=True, exist_ok=False)
        report = dict(passed=False, cases=[], candidateChanged=False, gamesPlayed=0,
                      stockfishLaunched=False, refereeTruthUsed=False,
                      createdAt=datetime.now(timezone.utc).isoformat())
        deadline = time.monotonic()+plan['resources']['maximumRuntimeSeconds']
        try:
            for case in plan['cases']:
                report['activeCase'] = case['id']
                result = probe(case, plan, out, min(deadline, time.monotonic()+plan['resources']['maximumSecondsPerCase']))
                report['cases'].append(result)
                print(json.dumps(result), flush=True)
            reproduced = sum(r['reproducedUnfinishedEmpty'] for r in report['cases'])
            rescued = sum(r['rescued'] for r in report['cases'])
            needed = max(plan['minimumRescues'], math.ceil(plan['minimumRescueFraction']*reproduced))
            gate = reproduced >= plan['minimumReproductions'] and rescued >= needed
            verify_files(plan)
            verify_files(manifest)
            verify_files(dict(expectedFilesSha256=identity['candidateFiles']))
            report.update(passed=True, activeCase=None, reproduced=reproduced, rescued=rescued,
                          mechanismGatePassed=gate,
                          limitations=[
                              'All targets are development histories selected by a fixed failure mechanism, not an independent strength cohort.',
                              'Timed reconstruction need not reproduce the original queue or support exactly. The extension continues the same newly replayed cursor, without a restart or resampling.',
                              'Referee truth is never used. Recovered current boards may still omit the actual state.',
                              'Only recovered support and up to32current-observation checks are tested; no search quality, new decision, or game strength is measured.',
                              'The26recorded completed-empty emergencies are outside this hypothesis and are not claimed rescued.',
                              'No automatic games, old100 continuation, export, upload, default change or counter-compression build follows.'])
        except BaseException as error:
            report['error'] = repr(error)
            raise
        finally:
            report['completedAt'] = datetime.now(timezone.utc).isoformat()
            save(out/'summary.json', report)


if __name__ == '__main__':
    main()
