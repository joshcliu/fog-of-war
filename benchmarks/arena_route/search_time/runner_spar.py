#!/usr/bin/env python3
"""Paired matches of a search-time variant against frozen Fogitos v7 on pinned CPU lanes.

runner_spar.py: runner.py plus a sparring opponent. A plan (or an arm) may carry "opponentEnv": settings
for the opponent's launcher, and an arm may name its own "opponentPackage". If the opponent's settings
contain FOW_TRUTH_SHARE the opponent is given the truth file, as a what-if candidate is: it is then a
bot that is told the board (FOW_TRUTH_LIFT), which no real bot is. Such an opponent stands in for the
arena's top teams, which attack a king from the fog two to three times as often as our own builds do.
Scores are from the candidate's side as always. Without those keys it behaves as runner.py.

Self-contained: needs only the course referee (copied next to this file), two
unpacked bot packages and a Python with python-chess and NumPy. It does not use
the repository's compute lock, remote worker or results tree.

  runner.py run --plan plan.json --out RUN_DIR --lanes 16
  runner.py summarize --out RUN_DIR
"""
import argparse
from collections import deque
import gzip
import json
import os
from pathlib import Path
import random
import resource
import signal
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
GAME_WALL_LIMIT = 45 * 60
INFRA_ATTEMPTS = 3


def parse_cpu_list(text):
    cpus = []
    for part in text.strip().split(','):
        if not part:
            continue
        lo, _, hi = part.partition('-')
        cpus.extend(range(int(lo), int(hi or lo) + 1))
    return cpus


def cpu_times():
    out = {}
    for line in Path('/proc/stat').read_text().splitlines():
        if line.startswith('cpu') and line[3].isdigit():
            fields = line.split()
            values = list(map(int, fields[1:]))
            out[int(fields[0][3:])] = (sum(values), values[3] + values[4])
    return out


def pick_lanes(count, sample=6.0, busy_limit=0.2, allowed=None, lane_cores=2):
    """Lanes of idle physical cores that no pinned job of ours uses: two cores (four threads) by default,
    or one core (two threads) for a strict reading of the arena's two-core limit.

    `allowed` restricts the choice to a CPU list such as '0-63,128-191'.
    """
    permitted = set(parse_cpu_list(allowed)) if allowed else None
    before = cpu_times()
    time.sleep(sample)
    after = cpu_times()
    busy = {c: 1 - (after[c][1] - before[c][1]) / max(1, after[c][0] - before[c][0]) for c in before}
    cores = {}
    for cpu in busy:
        siblings = Path(f'/sys/devices/system/cpu/cpu{cpu}/topology/thread_siblings_list').read_text()
        cores[siblings.strip()] = parse_cpu_list(siblings)
    reserved = set()
    uid, me = os.getuid(), os.getpid()
    for proc in Path('/proc').iterdir():
        if not proc.name.isdigit() or int(proc.name) == me:
            continue
        try:
            if proc.stat().st_uid != uid:
                continue
            for line in (proc / 'status').read_text().splitlines():
                if line.startswith('Cpus_allowed_list:'):
                    allowed = parse_cpu_list(line.split(':', 1)[1])
                    if len(allowed) < len(busy):
                        reserved.update(allowed)
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            pass
    free = sorted(sorted(v) for v in cores.values()
                  if all(busy[c] < busy_limit for c in v) and not reserved.intersection(v)
                  and (permitted is None or permitted.issuperset(v)))
    lanes = [sum(free[i:i + lane_cores], []) for i in range(0, len(free) - lane_cores + 1, lane_cores)][:count]
    return lanes, {'meanBusy': sum(busy.values()) / len(busy), 'freeCores': len(free),
                   'reservedCpus': len(reserved), 'loadAverage': os.getloadavg()}


def subtree_rss(roots):
    """Resident memory in MiB of each process tree rooted at the given pids (this account only)."""
    parent, rss, command = {}, {}, {}
    uid = os.getuid()
    for proc in Path('/proc').iterdir():
        if not proc.name.isdigit():
            continue
        try:
            if proc.stat().st_uid != uid:
                continue
            fields = (proc / 'stat').read_text().rsplit(')', 1)[1].split()
            parent[int(proc.name)] = int(fields[1])
            rss[int(proc.name)] = int(fields[21]) * os.sysconf('SC_PAGE_SIZE') / 2**20
            command[int(proc.name)] = (proc / 'cmdline').read_text().replace('\0', ' ')
        except (FileNotFoundError, ProcessLookupError, PermissionError, IndexError, ValueError):
            pass
    children = {}
    for pid, ppid in parent.items():
        children.setdefault(ppid, []).append(pid)

    def total(pid):
        return rss.get(pid, 0.) + sum(total(c) for c in children.get(pid, []))
    return {root: {command.get(c, ''): total(c) for c in children.get(root, [])} for root in roots}


def game_paths(out, arm, pair, color):
    stem = f'{arm}-{pair:03d}-{color}'
    return out / 'games' / f'{stem}.json.gz', out / 'games' / f'{stem}.row.json', out / 'metrics' / stem


def one_game(a):
    """Play one game in this process, pinned to the lane. Bots inherit the affinity."""
    os.sched_setaffinity(0, parse_cpu_list(a.cpus))
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    sys.path.insert(0, str(HERE))
    from referee import run_match
    out = Path(a.out)
    replay_path, row_path, metrics = game_paths(out, a.arm, a.pair, a.color)
    launch = [a.python, '-I', '-S', '-B']
    env = list(a.env)
    opponent_env = list(a.opponent_env)
    told = [e for e in (env, opponent_env) if any(item.startswith('FOW_TRUTH_SHARE=') for item in e)]
    if told:
        # What-if arms: keep a file equal to the true position so the candidate's search can be told it.
        import referee
        truth_path = Path(f'{metrics}.truth')
        truth_path.parent.mkdir(parents=True, exist_ok=True)
        plain_observation = referee.observation

        def telling_observation(board, side):
            temporary = truth_path.with_suffix('.truth.tmp')
            temporary.write_text(board.fen() + '\n')
            temporary.replace(truth_path)
            return plain_observation(board, side)
        referee.observation = telling_observation
        for e in told:
            e.append(f'FOW_TRUTH_FILE={truth_path.resolve()}')
    candidate = ['env', *env, *launch, f'{a.candidate}/launch.py', '--seed', str(a.candidate_seed),
                 '--metrics', f'{metrics}.candidate.jsonl']
    opponent = ['env', '-u', 'FOW_SEARCH_CAP', '-u', 'FOW_ATTACK_VALUE', '-u', 'FOW_SILENT_ATTACK', '-u', 'FOW_LAYER',
                *opponent_env,
                a.opponent_python or a.python, '-I', '-S', '-B',
                f'{a.opponent}/launch.py', '--seed', str(a.opponent_seed)]
    if a.opponent_metrics:
        opponent += ['--metrics', f'{metrics}.opponent.jsonl']
    white, black = (candidate, opponent) if a.color == 'white' else (opponent, candidate)
    started = time.time()
    replay = run_match(white, black, base=a.base, increment=a.increment, max_plies=1000,
                       white_name=a.arm if a.color == 'white' else 'v7',
                       black_name=a.arm if a.color == 'black' else 'v7')
    result, reason = replay['result'], replay['reason']
    infra = result == '*' or reason.startswith(('Bot startup failed', 'Infrastructure'))
    points = None
    if not infra:
        points = .5 if result == '1/2-1/2' else float((result == '1-0') == (a.color == 'white'))
    clocks = replay['frames'][-1].get('clocks')
    side = 0 if a.color == 'white' else 1
    row = dict(arm=a.arm, pair=a.pair, color=a.color, candidateSeed=a.candidate_seed,
               opponentSeed=a.opponent_seed, result=result, reason=reason,
               failedSide=replay.get('failedSide'), plies=len(replay['frames']) - 1, points=points,
               infra=infra, candidateClock=clocks[side] if clocks else None,
               opponentClock=clocks[1 - side] if clocks else None, cpus=a.cpus,
               wallSeconds=time.time() - started,
               maxChildRssMiB=resource.getrusage(resource.RUSAGE_CHILDREN).ru_maxrss / 1024)
    with gzip.open(replay_path, 'wt') as handle:
        json.dump(replay, handle)
    temporary = row_path.with_suffix('.tmp')
    temporary.write_text(json.dumps(row) + '\n')
    temporary.replace(row_path)


def run(a):
    plan = json.loads(Path(a.plan).read_text())
    out = Path(a.out)
    for name in ('games', 'metrics', 'logs'):
        (out / name).mkdir(parents=True, exist_ok=True)
    arms = plan['arms']
    pairs = a.pairs if a.pairs is not None else plan['pairsPerArm']
    only = a.arms.split(',') if a.arms else list(arms)
    jobs = [(pair, arm, color) for pair in range(a.first_pair, a.first_pair + pairs)
            for arm in only for color in ('white', 'black')]
    rows_path = out / 'rows.jsonl'
    finished = set()
    if rows_path.exists():
        for line in rows_path.read_text().splitlines():
            row = json.loads(line)
            finished.add((row['pair'], row['arm'], row['color']))
    queue = deque((job, 1) for job in jobs if job not in finished)
    lanes, load = pick_lanes(a.lanes, busy_limit=a.busy_limit, allowed=a.allowed_cpus, lane_cores=a.lane_cores)
    if len(lanes) < a.min_lanes:
        raise SystemExit(f'Only {len(lanes)} idle CPU lanes available; need {a.min_lanes}')
    manifest = dict(plan=plan['id'], startedAt=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()),
                    host=os.uname().nodename, lanes=lanes, requestedLanes=a.lanes, load=load,
                    scheduledGames=len(queue), alreadyFinished=len(finished), pid=os.getpid())
    with (out / 'manifest.jsonl').open('a') as handle:
        handle.write(json.dumps(manifest) + '\n')
    print(json.dumps(manifest), flush=True)
    stop = {'now': False}
    signal.signal(signal.SIGTERM, lambda *_: stop.update(now=True))
    signal.signal(signal.SIGINT, lambda *_: stop.update(now=True))
    running, infra_failures, last_report, last_memory, peaks = {}, 0, 0, 0, {}
    base, increment = plan['clock']
    while queue or running:
        for lane in range(len(lanes)):
            if lane in running or not queue or stop['now']:
                continue
            (pair, arm, color), attempt = queue.popleft()
            for stale in game_paths(out, arm, pair, color)[:2]:
                stale.unlink(missing_ok=True)
            for stale in (out / 'metrics').glob(f'{arm}-{pair:03d}-{color}.*'):
                stale.unlink()
            command = [sys.executable, '-B', str(Path(__file__).resolve()), 'game', '--out', str(out),
                       '--arm', arm, '--pair', str(pair), '--color', color,
                       '--cpus', ','.join(map(str, lanes[lane])), '--python', plan['python'],
                       '--candidate', arms[arm].get('package', plan.get('candidatePackage')),
                       '--opponent', arms[arm].get('opponentPackage', plan['opponentPackage']),
                       *[item for key, value in arms[arm].get('opponentEnv', plan.get('opponentEnv', {})).items()
                         for item in ('--opponent-env', f'{key}={value}')],
                       '--candidate-seed', str(plan['firstSeed'] + pair),
                       '--opponent-seed', str(plan['firstSeed'] + 1_000_000 + pair),
                       '--base', str(base), '--increment', str(increment),
                       '--opponent-metrics', str(int(plan.get('opponentMetrics', True))),
                       '--opponent-python', plan.get('opponentPython', plan['python']),
                       *[item for key, value in arms[arm]['env'].items() for item in ('--env', f'{key}={value}')]]
            log = (out / 'logs' / f'{arm}-{pair:03d}-{color}.log').open('ab')
            running[lane] = (subprocess.Popen(command, stdout=log, stderr=log), (pair, arm, color),
                             attempt, time.time(), log)
        time.sleep(2)
        if time.time() - last_memory > 10:
            # Peak resident memory of each bot's whole process tree; the arena allows 4 GiB per bot.
            last_memory = time.time()
            trees = subtree_rss([entry[0].pid for entry in running.values()])
            for lane, (proc, job, attempt, started, log) in running.items():
                (pair, arm, color) = job
                package = arms[arm].get('package', plan.get('candidatePackage'))
                peak = peaks.setdefault(job, {'candidate': 0., 'opponent': 0.})
                for command, mib in trees.get(proc.pid, {}).items():
                    side = 'candidate' if f'{package}/' in command else 'opponent'
                    peak[side] = max(peak[side], mib)
        for lane, (proc, job, attempt, started, log) in list(running.items()):
            if proc.poll() is None:
                if time.time() - started > GAME_WALL_LIMIT:
                    proc.terminate()
                continue
            log.close()
            del running[lane]
            pair, arm, color = job
            row_path = game_paths(out, arm, pair, color)[1]
            row = json.loads(row_path.read_text()) if row_path.exists() else dict(
                arm=arm, pair=pair, color=color, infra=True, points=None, reason='runner process failed',
                result='*', exitCode=proc.returncode)
            row['attempt'] = attempt
            peak = peaks.pop(job, {})
            row['candidatePeakRssMiB'] = round(peak.get('candidate', 0.))
            row['opponentPeakRssMiB'] = round(peak.get('opponent', 0.))
            if row['infra']:
                infra_failures += 1
                with (out / 'infra.jsonl').open('a') as handle:
                    handle.write(json.dumps(row) + '\n')
                if attempt < INFRA_ATTEMPTS:
                    queue.append((job, attempt + 1))
                continue
            with rows_path.open('a') as handle:
                handle.write(json.dumps(row) + '\n')
        if time.time() - last_report > 60:
            last_report = time.time()
            progress = dict(at=time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime()), queued=len(queue),
                            running=len(running), infraFailures=infra_failures, stopping=stop['now'],
                            load=os.getloadavg())
            (out / 'progress.json').write_text(json.dumps(progress) + '\n')
        if stop['now'] and not running:
            break
    summarize(a)


def summarize(a):
    out = Path(a.out)
    rows = [json.loads(line) for line in (out / 'rows.jsonl').read_text().splitlines()]
    arms = {}
    for row in rows:
        arms.setdefault(row['arm'], []).append(row)
    rng = random.Random(20261127)
    report = {}
    for arm, games in sorted(arms.items()):
        by_pair = {}
        for game in games:
            by_pair.setdefault(game['pair'], {})[game['color']] = game['points']
        complete = [sum(v.values()) / 2 for v in by_pair.values() if len(v) == 2]
        draws = [sum(complete[rng.randrange(len(complete))] for _ in complete) / len(complete)
                 for _ in range(10000)] if complete else []
        draws.sort()
        side = lambda color: [g['points'] for g in games if g['color'] == color]
        report[arm] = dict(
            games=len(games), points=sum(g['points'] for g in games),
            wins=sum(g['points'] == 1 for g in games), draws=sum(g['points'] == .5 for g in games),
            losses=sum(g['points'] == 0 for g in games),
            scorePercent=round(100 * sum(g['points'] for g in games) / len(games), 1),
            completePairs=len(complete),
            pairedBootstrap95=[round(100 * draws[249], 1), round(100 * draws[9749], 1)] if draws else None,
            whitePercent=round(100 * sum(side('white')) / max(1, len(side('white'))), 1),
            blackPercent=round(100 * sum(side('black')) / max(1, len(side('black'))), 1),
            candidateFailures=sum(g['failedSide'] == g['color'] for g in games),
            opponentFailures=sum(g['failedSide'] not in (None, g['color']) for g in games),
            reasons={r: sum(g['reason'] == r for g in games) for r in sorted({g['reason'] for g in games})},
            medianPlies=sorted(g['plies'] for g in games)[len(games) // 2],
            medianCandidateClock=round(sorted(g['candidateClock'] for g in games)[len(games) // 2], 1),
            medianOpponentClock=round(sorted(g['opponentClock'] for g in games)[len(games) // 2], 1),
            candidatePeakRssMiB=round(max(g.get('candidatePeakRssMiB', 0) for g in games)),
            opponentPeakRssMiB=round(max(g.get('opponentPeakRssMiB', 0) for g in games)))
    (out / 'summary.json').write_text(json.dumps(report, indent=2) + '\n')
    print(json.dumps(report, indent=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='action', required=True)
    r = sub.add_parser('run')
    r.add_argument('--plan', required=True)
    r.add_argument('--out', required=True)
    r.add_argument('--lanes', type=int, default=16)
    r.add_argument('--pairs', type=int, help='Override pairs per arm (smoke tests only)')
    r.add_argument('--arms', help='Comma-separated subset of arms (smoke tests only)')
    r.add_argument('--first-pair', type=int, default=0, help='Smoke tests use pairs outside the study range')
    r.add_argument('--allowed-cpus', help="Only use these CPUs, e.g. '0-63,128-191'")
    r.add_argument('--busy-limit', type=float, default=0.2, help='A core counts as idle below this busy share')
    r.add_argument('--min-lanes', type=int, default=1)
    r.add_argument('--lane-cores', type=int, default=2, help='Physical cores per lane (1 = two hardware threads)')
    s = sub.add_parser('summarize')
    s.add_argument('--out', required=True)
    g = sub.add_parser('game')
    for name in ('out', 'arm', 'color', 'cpus', 'python', 'candidate', 'opponent'):
        g.add_argument('--' + name, required=True)
    for name in ('pair', 'candidate-seed', 'opponent-seed'):
        g.add_argument('--' + name, type=int, required=True)
    g.add_argument('--base', type=float, required=True)
    g.add_argument('--increment', type=float, required=True)
    g.add_argument('--env', action='append', default=[])
    g.add_argument('--opponent-env', action='append', default=[])
    g.add_argument('--opponent-metrics', type=int, default=1)
    g.add_argument('--opponent-python')
    a = parser.parse_args()
    {'run': run, 'summarize': summarize, 'game': one_game}[a.action](a)


if __name__ == '__main__':
    main()
