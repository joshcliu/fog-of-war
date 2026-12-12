"""Measure counter variants in retained beliefs; never merge or choose a move.

Only the observer's delivered wire observations and own recorded moves enter
the native enumerator. No referee board, opponent move, Stockfish or search is
used. Matching the first four FEN fields is a descriptive grouping, NOT an
assertion that the grouped states are equivalent under the draw rules.
"""
import argparse
from collections import Counter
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
from benchmarks.misty_belief_rules_audit.locate import completed_absent, read, save


def private_fixture(path, side):
    replay = read(path)
    assert not replay.get('failedSide') and not replay['protocol'].get('truncated')
    wire, own = {}, {}
    for event in replay['protocol']['events']:
        if event['side'] != side:
            continue
        text, ply = event['text'], event['ply']
        if event['direction'] == 'input' and len(text) == 64 and set(text) <= set('?-PNBRQKpnbrqk'):
            assert ply not in wire
            wire[ply] = text
        elif event['direction'] == 'output' and text.startswith('move '):
            assert ply not in own
            own[ply] = text.split()[1]
    assert wire and set(wire) == set(range(max(wire)+1))
    return wire, own


def describe_support(enumerator, deadline):
    groups = {}
    halfmoves, fullmoves = Counter(), Counter()
    digest = hashlib.sha256()
    for start in range(0, enumerator.size, 4096):
        assert time.monotonic() < deadline, 'Support scan exceeded registered budget'
        fens = enumerator.native.get_by_index(list(range(start, min(start+4096, enumerator.size))))
        for fen in fens:
            fields = fen.split()
            assert len(fields) == 6
            key = ' '.join(fields[:4])
            pair = int(fields[4]), int(fields[5])
            variants = groups.setdefault(key, set())
            assert pair not in variants, 'Duplicate complete FEN in native distinct set'
            variants.add(pair)
            halfmoves[pair[0]] += 1
            fullmoves[pair[1]] += 1
            digest.update(fen.encode()+b'\n')
    multiplicities = Counter(len(v) for v in groups.values())
    n = enumerator.size
    assert sum(k*v for k,v in multiplicities.items()) == n
    return dict(fullStates=n, distinctFirstFourFenFields=len(groups),
                counterVariantSlots=n-len(groups),
                counterVariantFraction=(n-len(groups))/n if n else 0.,
                multiplicityHistogram=dict(sorted(multiplicities.items())),
                halfmoveHistogram=dict(sorted(halfmoves.items())),
                fullmoveHistogram=dict(sorted(fullmoves.items())),
                halfmoveAtLeast80=sum(v for k,v in halfmoves.items() if k >= 80),
                maximumVariantsPerGroup=max(multiplicities, default=0),
                completeSupportSha256=digest.hexdigest())


def measure(case, plan, out, deadline):
    import chess
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_deadline_contract.adapter import LedgerEnumerator

    folder = ROOT/case['game']
    game = read(folder/'summary.json')['games'][0]
    assert (game['opponent'], game['seed'], game['color']) == (case['opponent'], case['seed'], case['color'])
    assert not game['failure'] and read(folder/'audit.json')['passed']
    wire, own = private_fixture(folder/game['replay'], case['color'])
    side = case['color'] == 'white'
    history = PrivateHistory(side)
    enum = LedgerEnumerator(side, game['seed'])
    rows, support = [], None
    original = {r['ply']: r for r in game['metrics']}
    last = min(max(wire), case['lastPly'])
    for ply in range(last+1):
        assert time.monotonic() < deadline, 'Private replay exceeded registered budget'
        obs = history.accept(wire[ply])
        if ply:
            own_transition = (ply % 2 == 1) == side
            if own_transition:
                enum.update_own_move(chess.Move.from_uci(own[ply-1]), obs)
            else:
                enum.update_opp_move(obs)
        if (ply % 2 == 0) != side:
            continue
        start = time.monotonic()
        enum.advance(min(deadline, start+plan['resources']['maximumSecondsPerUpdate']))
        stats = enum.native.stats()
        scheduling = enum.native.scheduling_stats()
        row = dict(ply=ply, currentWorlds=enum.size, complete=stats[3], truncated=stats[4],
                   droppedContinuations=scheduling[2], pending=stats[0],
                   updateSeconds=time.monotonic()-start)
        rows.append(row)
        save(out/f"{case['id']}-ply-{ply:03}.json", row)
        assert stats[3], 'Offline update did not complete; no substitution or retry'
        if case['role'] == 'development':
            assert stats[1] == original[ply]['currentWorlds'] and stats[4] == original[ply]['truncated']
            assert enum.digest == original[ply]['digest'] and len(enum.events) == original[ply]['endpoint']
            assert scheduling[2] == 0
        # Measure the first completed full output cap, before looking at any
        # outcome or actual board. This is a fixed rule, not a best checkpoint.
        if stats[4] and enum.size == 262144:
            support = dict(ply=ply, **describe_support(enum, deadline))
            break
        if not enum.size:
            break
    report = dict(id=case['id'], role=case['role'], game=case['game'],
                  seed=case['seed'], color=case['color'], decisionEndpoints=len(rows),
                  rows=rows, firstCompletedFullCap=support,
                  reachedFullCap=support is not None, candidateChanged=False)
    save(out/(case['id']+'.json'), report)
    return report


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
        report = dict(passed=False, createdAt=datetime.now(timezone.utc).isoformat(),
                      cases=[], candidateChanged=False, gamesPlayed=0,
                      stockfishLaunched=False, refereeTruthUsed=False)
        deadline = time.monotonic()+plan['resources']['maximumRuntimeSeconds']
        try:
            for case in plan['cases']:
                report['activeCase'] = case['id']
                row = measure(case, plan, out, min(deadline, time.monotonic()+plan['resources']['maximumSecondsPerCase']))
                report['cases'].append(row)
                print(json.dumps({'case':case['id'], 'firstFullCap':row['firstCompletedFullCap']}), flush=True)
            cap_rows = [r for r in report['cases'] if r['reachedFullCap']]
            enough = lambda r: r['firstCompletedFullCap']['counterVariantFraction'] >= plan['minimumVariantFraction']
            development = [r for r in cap_rows if r['role'] == 'development']
            validation = [r for r in cap_rows if r['role'] == 'additional-history']
            worth = bool(development and enough(development[0]) and
                         sum(enough(r) for r in validation) >= plan['minimumAdditionalHistories'])
            verify_files(plan)
            verify_files(manifest)
            verify_files(dict(expectedFilesSha256=identity['candidateFiles']))
            report.update(passed=True, counterCompressionWorthDesigning=worth,
                          activeCase=None,
                          additionalHistoriesAtCap=len(validation),
                          additionalHistoriesMeetingFraction=sum(enough(r) for r in validation),
                          limitations=[
                              'First-four-field groups are not fully equivalent game states: the referee has a50-move draw rule.',
                              'No counters are discarded or merged, no replacement representation or playing policy is tested.',
                              'Additional histories were fixed by schedule rather than outcomes but belong to an already observed cohort; not independent strength validation.',
                              'Counts describe retained support, not all logically compatible histories or posterior probabilities.',
                              'Offline completed updates use up to10seconds; no claim of equal wall-clock game performance.',
                              'No automatic build, safety, strength, original100 continuation, export or upload follows.'])
        except BaseException as error:
            report['error'] = repr(error)
            raise
        finally:
            report['completedAt'] = datetime.now(timezone.utc).isoformat()
            save(out/'summary.json', report)


if __name__ == '__main__':
    main()
