#!/usr/bin/env python3
"""Replay private histories into a packaged Fogitos bot and record its move at the decision.

The harness stands in for the package's supervisor (player.py). Before each of the
defender's own turns it sends the same observations and clock the referee sent, then
tells the workers which move was actually played, exactly as the supervisor does after
it commits a move. At the last turn the bot's own choice is kept and checked against
the replies that are safe on the true board.

  replay.py run --cases CASES.jsonl.gz --package PACKAGE_DIR --out RUN_DIR --lanes 8
  replay.py summarize --out RUN_DIR
"""
import argparse
from collections import Counter, deque
import gzip
import hashlib
import json
import os
from pathlib import Path
import runpy
import signal
import subprocess
import sys
import time
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
for folder in (HERE, HERE.parent / 'search_time'):
    if (folder / 'runner.py').exists():
        sys.path.insert(0, str(folder))
from runner import parse_cpu_list, pick_lanes  # noqa: E402

CASE_WALL_LIMIT = 20 * 60
KEPT_METRICS = ('positions', 'rootWorlds', 'carriedWorlds', 'freshWorlds', 'empty', 'searchSeconds',
                'kingRiskWhole', 'kingRiskSample', 'kingRiskLeast', 'kingOverride', 'kingSearchedMove', 'weightedBelief',
                'truthPrior', 'truthPriorAll', 'truthBeliefLift', 'truthBeliefRank', 'truthInBelief', 'silentRoots', 'silentPrior',
                'beliefSeconds', 'tacticalSwaps', 'sampleCandidates', 'samplerExpired', 'expansions',
                'iterations', 'infosets', 'mixedActions', 'pmax', 'strategy', 'approximateBelief',
                'reserveAttempts', 'reserveSuccesses', 'overflowUpdates',
                'ownRiskSearched', 'ownRiskBest', 'ownRiskLeast', 'ownRiskSafeMoves', 'legalMoves',
                'layerOverride', 'layerSearchedMove', 'layerSearchedScore', 'layerBestScore',
                'layerSearchedValue', 'layerBestValue', 'attackBest', 'attackValue', 'attackOverride',
                'layerValueSpread', 'layerSearchedRank', 'layerDistinctValues', 'exposureSearched', 'exposureBest',
                'lastMove', 'meanMove', 'heldMove', 'meanShare', 'lastShare', 'topChanges', 'loopExpansions',
                'silentRoots', 'silentShare', 'silentTarget', 'silentPrior',
                'engineBoards', 'engineBoardsAll', 'engineFailures', 'engineSeconds', 'beliefRepairs', 'beliefTrims',
                'deepBoards', 'deepJobs', 'deepSeconds', 'deepChosen', 'deepBest', 'deepChosenSearch', 'deepBestSearch',
                'deepOverride', 'deepSearchedMove', 'deepCheckFailed', 'deepScanMoves', 'deepFromScan',
                'deepBroad', 'deepTail', 'deepBroadBoards', 'deepVeto',
                'unpredictOpen', 'unpredictChosen', 'unpredictPick', 'unpredictSwitch', 'unpredictSearchedMove', 'unpredictFailed',
                'stealthTurn', 'stealthShown', 'kingRiskCount', 'kingRiskWeight', 'kingRiskBestWhole', 'kingUnderstated',
                'kingValueSearched', 'kingRereadSearched', 'kingRereadBest', 'kingRiskUsed', 'kingRiskBestUsed', 'kingScanned', 'kingBase', 'kingExcess', 'kingSelfRule',
                'pieceLossWhole', 'pieceLossSample', 'pieceLossBestWhole', 'pieceLossBestSample', 'pieceRereadSearched', 'pieceRereadBest',
                'pieceScanned', 'pieceCheckSeconds', 'pieceUnderstated', 'pieceOverride', 'pieceSearchedMove',
                'posteriorSelected', 'posteriorOverlap', 'modelMix', 'modelCut', 'modelNodes', 'modelAttack', 'modelAttackNodes',
                'gadgetKl', 'nodes')


def one_case(a):
    os.sched_setaffinity(0, parse_cpu_list(a.cpus))
    package = Path(a.package).resolve()
    case = json.loads(Path(a.case).read_text())
    for item in a.env:
        key, _, value = item.partition('=')
        os.environ[key] = value
    # The harness stands in for launch.py too: take the release's own defaults unless --env overrides them.
    launcher = package / 'launch.py'
    if launcher.exists():
        for key, value in runpy.run_path(str(launcher)).get('DEFAULTS', {}).items():
            os.environ.setdefault(key, value)
    runpy.run_path(str(package / 'thp_policy.py'))['configure'](allow_unsupported=True)
    os.environ.update(
        FOW_TACTICAL32='tactical', FOW_STREAMED_SEARCH='0', FOW_PRIOR_PYTHON=sys.executable,
        FOW_PRIOR_SCRIPT=str(package / 'benchmarks/v6_tactical_sampler/server.py'),
        FOW_PRIOR_MODEL=str(package / 'model'),
        OPENBLAS_NUM_THREADS='1', OMP_NUM_THREADS='1', MKL_NUM_THREADS='1')
    sys.path.insert(0, str(package))
    import player
    seed = int(hashlib.sha256(case['id'].encode()).hexdigest()[:12], 16)
    args = SimpleNamespace(brain=str(package / 'bin/brain'), engine=str(package / 'bin/stockfish14'),
                           seed=seed, rounds=0)
    side = case['color'][0]
    truth_path = None
    if case.get('truths'):
        # Labelled cases: a logging build is told the true board at each turn (it does not use it to play).
        truth_path = Path(a.out_file).with_suffix('.truth')
        os.environ['FOW_TRUTH_FILE'] = str(truth_path)
        os.environ.setdefault('FOW_TRUTH_SHARE', '0')
        os.environ['FOW_ROOT_LOG'] = str(Path(a.out_file).with_suffix('.boards.jsonl'))
    started_case = time.time()
    brain = standby = None
    row = dict(id=case['id'], set=case['set'], seed=seed, turns=len(case['turns']))
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    try:
        brain = player.Worker(args, 'candidate', side)
        standby = player.Worker(args, 'standby', side)
        actual, empty_turns, late_turns, agreed, answered = '-', 0, 0, 0, 0
        for seq, turn in enumerate(case['turns'], 1):
            final = seq == len(case['turns'])
            started = time.monotonic()
            bank = turn['bank']
            if a.final_bank:
                # Reference runs: an ordinary search on the earlier turns, a long one at the decision.
                bank = a.final_bank if final else min(bank, 2.6)
            hard = started + (max(30., bank * .1) if a.final_bank else max(0., bank - min(2., bank * .25)))
            if truth_path is not None:
                temporary = truth_path.with_suffix('.truth.tmp')
                temporary.write_text(case['truths'][seq - 1] + '\n')
                temporary.replace(truth_path)
            packet = player.wire(seq, actual, '-', bank, hard, turn['views'])
            standby.send(packet)
            fallback = standby.read(started + max(.01, bank))
            if fallback is None:
                raise RuntimeError('standby unavailable before bank')
            brain.send(packet)
            answer = brain.read(hard)
            late = answer is None
            if late:
                late_turns += 1
                answer = brain.read(time.monotonic() + 120)
                if answer is None:
                    raise RuntimeError('worker did not answer a replayed turn')
            if answer['seq'] != seq:
                raise RuntimeError('out-of-order reply')
            searched = answer['choice'] != '-'
            empty_turns += not searched
            if searched and not final:
                answered += 1
                agreed += answer['choice'] == turn['move']
            if final:
                usable = searched and not late
                choice = answer['choice'] if usable else fallback['choice']
                row.update(choice=choice, source='search' if usable else 'deadline' if late else 'empty',
                           safe=choice in case['safe'], fallbackChoice=fallback['choice'],
                           fallbackSafe=fallback['choice'] in case['safe'],
                           searchChoice=answer['choice'], replySeconds=time.monotonic() - started,
                           metrics={k: answer[k] for k in KEPT_METRICS if k in answer})
            actual = turn['move']
        row.update(emptyTurnsBefore=empty_turns - (row['source'] == 'empty'), lateTurns=late_turns,
                   replayAgreement=agreed / answered if answered else None, error=None)
    except Exception as error:  # A failed replay is recorded, never scored as safe or unsafe.
        row.update(error=f'{type(error).__name__}: {error}')
    finally:
        for worker in (brain, standby):
            if worker is not None:
                try:
                    worker.close()
                except Exception:
                    pass
    row['wallSeconds'] = time.time() - started_case
    temporary = Path(a.out_file + '.tmp')
    temporary.write_text(json.dumps(row) + '\n')
    temporary.replace(a.out_file)


def load_cases(path, sets, limit):
    with gzip.open(path, 'rt') as handle:
        cases = [json.loads(line) for line in handle]
    cases = [c for c in cases if c['set'] in sets]
    if limit:
        kept = []
        for label in sets:
            kept.extend([c for c in cases if c['set'] == label][:limit])
        cases = kept
    return cases


def run(a):
    out = Path(a.out)
    for name in ('cases', 'rows', 'logs'):
        (out / name).mkdir(parents=True, exist_ok=True)
    cases = load_cases(a.cases, a.sets.split(','), a.limit)
    rows_path = out / 'rows.jsonl'
    done = {json.loads(line)['id'] for line in rows_path.read_text().splitlines()} if rows_path.exists() else set()
    queue = deque(c for c in cases if c['id'] not in done)
    lanes, load = pick_lanes(a.lanes, busy_limit=a.busy_limit, allowed=a.allowed_cpus)
    if len(lanes) < a.min_lanes:
        raise SystemExit(f'Only {len(lanes)} idle CPU lanes available; need {a.min_lanes}')
    manifest = dict(startedAt=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), package=a.package,
                    env=a.env, cases=a.cases, scheduled=len(queue), alreadyDone=len(done), lanes=lanes,
                    load=load, pid=os.getpid(),
                    brainSha256=hashlib.sha256((Path(a.package) / 'bin/brain').read_bytes()).hexdigest())
    with (out / 'manifest.jsonl').open('a') as handle:
        handle.write(json.dumps(manifest) + '\n')
    print(json.dumps(manifest), flush=True)
    stop = {'now': False}
    signal.signal(signal.SIGTERM, lambda *_: stop.update(now=True))
    signal.signal(signal.SIGINT, lambda *_: stop.update(now=True))
    running, last_report = {}, 0
    while queue or running:
        for lane in range(len(lanes)):
            if lane in running or not queue or stop['now']:
                continue
            case = queue.popleft()
            case_file = out / 'cases' / f"{case['id']}.json"
            case_file.write_text(json.dumps(case))
            row_file = out / 'rows' / f"{case['id']}.json"
            row_file.unlink(missing_ok=True)
            command = [sys.executable, '-B', str(Path(__file__).resolve()), 'case', '--case', str(case_file),
                       '--package', a.package, '--out-file', str(row_file),
                       '--cpus', ','.join(map(str, lanes[lane])), '--final-bank', str(a.final_bank),
                       *[x for e in a.env for x in ('--env', e)]]
            log = (out / 'logs' / f"{case['id']}.log").open('ab')
            running[lane] = (subprocess.Popen(command, stdout=log, stderr=log), case, time.time(), log, row_file)
        time.sleep(1)
        for lane, (proc, case, started, log, row_file) in list(running.items()):
            if proc.poll() is None:
                if time.time() - started > CASE_WALL_LIMIT:
                    proc.terminate()
                continue
            log.close()
            del running[lane]
            row = json.loads(row_file.read_text()) if row_file.exists() else dict(
                id=case['id'], set=case['set'], error=f'replay process exited {proc.returncode}')
            with rows_path.open('a') as handle:
                handle.write(json.dumps(row) + '\n')
        if time.time() - last_report > 60:
            last_report = time.time()
            (out / 'progress.json').write_text(json.dumps(dict(
                at=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), queued=len(queue),
                running=len(running), stopping=stop['now'], load=os.getloadavg())) + '\n')
        if stop['now'] and not running:
            break
    if any(c['set'] not in ('decision', 'labeled') for c in cases):     # decision cases are scored by decision_bench/score.py
        summarize(a)


def summarize(a):
    out = Path(a.out)
    rows = [json.loads(line) for line in (out / 'rows.jsonl').read_text().splitlines()]
    cases = {}
    for path in (out / 'cases').glob('*.json'):
        case = json.loads(path.read_text())
        cases[case['id']] = case
    report = {}
    for label in sorted({r['set'] for r in rows}):
        group = [r for r in rows if r['set'] == label]
        scored = [r for r in group if not r.get('error')]

        def unsafe(items):
            return dict(n=len(items), unsafePercent=round(100 * sum(not r['safe'] for r in items) / len(items), 1)) if items else dict(n=0)

        by_source = {s: unsafe([r for r in scored if r['source'] == s]) for s in sorted({r['source'] for r in scored})}
        original_lost = [r for r in scored if cases[r['id']]['recordedLost']]
        original_safe = [r for r in scored if not cases[r['id']]['recordedLost']]
        level = [r for r in scored if cases[r['id']]['materialBalance'] >= -1]
        early = [r for r in scored if cases[r['id']]['ply'] < 60]
        pieces = Counter()
        for r in scored:
            piece = cases[r['id']]['attackers'][0]['piece']
            pieces[piece] += 1
            pieces[piece + ' unsafe'] += not r['safe']
        report[label] = dict(
            cases=len(group), replayErrors=len(group) - len(scored), botUnsafe=unsafe(scored),
            originalDefenderUnsafePercent=round(100 * len(original_lost) / max(1, len(scored)), 1),
            bySource=by_source, whereOriginalLost=unsafe(original_lost), whereOriginalSurvived=unsafe(original_safe),
            materialLevel=unsafe(level), beforePly60=unsafe(early),
            fallbackMoveUnsafePercent=round(100 * sum(not r['fallbackSafe'] for r in scored) / max(1, len(scored)), 1),
            byAttacker={p: dict(n=pieces[p], unsafePercent=round(100 * pieces[p + ' unsafe'] / pieces[p], 1))
                        for p in 'qrbnp' if pieces[p]},
            casesWithEarlierEmptyBelief=sum(bool(r['emptyTurnsBefore']) for r in scored),
            medianWallSeconds=round(sorted(r['wallSeconds'] for r in group)[len(group) // 2], 1),
            errors=dict(Counter(r['error'].split(':')[0] for r in group if r.get('error'))))
    (out / 'summary.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='action', required=True)
    r = sub.add_parser('run')
    r.add_argument('--cases', required=True)
    r.add_argument('--package', required=True)
    r.add_argument('--out', required=True)
    r.add_argument('--lanes', type=int, default=8)
    r.add_argument('--min-lanes', type=int, default=1, help='Refuse to start with fewer idle lanes')
    r.add_argument('--allowed-cpus', help="Only use these CPUs, e.g. '0-63,128-191'")
    r.add_argument('--busy-limit', type=float, default=0.2)
    r.add_argument('--sets', default='fogitos,field')
    r.add_argument('--limit', type=int, help='First N cases of each set (smoke tests)')
    r.add_argument('--env', action='append', default=[], help='KEY=VALUE for the bot, repeatable')
    r.add_argument('--final-bank', type=float, default=0., help='Reference runs: clock shown at the decision; earlier turns see at most 2.6 s')
    s = sub.add_parser('summarize')
    s.add_argument('--out', required=True)
    c = sub.add_parser('case')
    for name in ('case', 'package', 'out-file', 'cpus'):
        c.add_argument('--' + name, required=True)
    c.add_argument('--env', action='append', default=[])
    c.add_argument('--final-bank', type=float, default=0.)
    a = parser.parse_args()
    {'run': run, 'summarize': summarize, 'case': one_case}[a.action](a)


if __name__ == '__main__':
    main()
