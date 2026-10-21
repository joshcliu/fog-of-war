"""Describe the root-budget hypothesis and prepare its frozen 48-game screen.

This script only reads completed experiments and writes a proposed plan/report.
It never launches a match. The 64/128 knobs request actual-history root fill
targets, not caps on roots retained by subgame reuse. Existing metrics do not measure
search depth, so expansion counts are reported only as throughput proxies.
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import statistics

ROOT = Path(__file__).resolve().parents[1]
STUDY = ROOT / 'results/research-round-2026-10-20'
SNAPSHOT = 'results/arena-openings-v1'
CHAMPION_SHA = '4eebfd996d3af286c1032b09d18f4b873ac59d626ed36da1f27e1a4c3f58d93d'
SEEDS = list(range(41001, 41013))


def quantile(values, fraction):
    values = sorted(values)
    if not values:
        return None
    position = fraction * (len(values) - 1)
    lo = int(position)
    hi = min(lo + 1, len(values) - 1)
    return values[lo] + (values[hi] - values[lo]) * (position - lo)


def describe(values):
    if not values:
        return {'n': 0}
    return {'n': len(values), 'mean': statistics.mean(values),
            'median': statistics.median(values), 'p90': quantile(values, .9),
            'maximum': max(values)}


def metrics(paths, side):
    result = []
    for path in paths:
        summary = json.loads(path.read_text())
        for game in summary['games']:
            if side == 'candidate':
                records = game['metrics']
            else:
                name = f"{game['seed']}-{game['color']}-opponent-metrics.jsonl"
                records = [json.loads(line) for line in (path.parent / name).read_text().splitlines()]
            result.extend(records)
    return result


def metric_summary(records, target):
    solved = [m for m in records if not m.get('fallback', False) and m.get('rootWorlds', 0)]
    out = {'decisions': len(records), 'solvedDecisions': len(solved),
           'fallbackDecisions': sum(bool(m.get('fallback', False)) for m in records),
           'targetRootCount': target,
           'actualRootsAboveTarget': sum(m['rootWorlds'] > target for m in solved),
           'noFreshRoots': sum(m.get('freshWorlds', 0) == 0 for m in solved),
           'depletedDecisions': sum(bool(m.get('depleted', False)) for m in records),
           'searchDeadlineEvents': sum('search-deadline:' in event
                                     for m in records for event in m.get('resourceEvents', []))}
    for field in ('positions', 'rootWorlds', 'carriedWorlds', 'offPathWorlds', 'freshWorlds',
                  'infosets', 'iterations', 'expansions', 'constructionSeconds',
                  'searchSeconds', 'beliefSeconds', 'decisionSeconds'):
        out[field] = describe([m[field] for m in solved if field in m])
    total_search = sum(m['searchSeconds'] for m in solved)
    out['aggregateConstructionFractionOfSearch'] = (sum(m['constructionSeconds'] for m in solved) / total_search
                                                   if total_search else None)
    out['expansionsPerSearchSecond'] = (sum(m.get('expansions', 0) for m in solved) / total_search
                                      if total_search else None)
    out['iterationsPerSearchSecond'] = (sum(m.get('iterations', 0) for m in solved) / total_search
                                      if total_search else None)
    out['expansionsPerActualRoot'] = describe([m.get('expansions', 0) / m['rootWorlds'] for m in solved])
    out['totalRootNodes'] = describe([m.get('carriedWorlds', 0) + m.get('freshWorlds', 0) for m in solved])
    large = [m for m in solved if m.get('positions', 0) > 256]
    out['whenBeliefExceeds256'] = {
        'decisions': len(large),
        'actualRoots': describe([m['rootWorlds'] for m in large]),
        'freshRoots': describe([m.get('freshWorlds', 0) for m in large]),
        'noFreshRoots': sum(m.get('freshWorlds', 0) == 0 for m in large),
        'constructionSeconds': describe([m['constructionSeconds'] for m in large]),
        'decisionSeconds': describe([m['decisionSeconds'] for m in large if 'decisionSeconds' in m]),
    }
    out['limitations'] = [
        'Descriptive trajectory-level summaries; different actions cause different positions and workloads.',
        'SearchSeconds includes construction and settlement. Expansions include mandatory root expansion.',
        'A carried root can retain a subtree; root count, expansions/root and iterations are not tree depth.',
        'StockfishCalls is cumulative per process, so individual-turn throughput needs per-game differences.',
    ]
    return out


def historical_analysis():
    old = ROOT / 'results/belief-study-roots64-12001/summary.json'
    normal = sorted((ROOT / 'results').glob('knowledge-budget-continuation-*/summary.json'))
    normal += sorted((ROOT / 'results').glob('knowledge-gated-budget-*/summary.json'))
    games = [g for p in normal for g in json.loads(p.read_text())['games']]
    elapsed = [g['seconds'] for g in games]
    return {
        'historical64vs256AtPoint15Seconds': {
            'source': str(old.relative_to(ROOT)),
            'candidate64': metric_summary(metrics([old], 'candidate'), 64),
            'opponent256': metric_summary(metrics([old], 'opponent'), 256),
            'strengthInference': 'The previous 5-3 screen is unconfirmed and is not evidence of a reliable gain.',
        },
        'historicalUnchangedChampionAtOneSecond': {
            'sources': [str(p.relative_to(ROOT)) for p in normal],
            'note': 'Only unchanged opponent-side metrics; candidate opponents had continuation experiments enabled.',
            'metrics': metric_summary(metrics(normal, 'opponent'), 256),
        },
        'runtimeForecast': {
            'sourceGameCount': len(games), 'secondsPerGame': describe(elapsed),
            'plies': describe([g['plies'] for g in games]),
            'full48GameMinutesAtHistoricalMean': statistics.mean(elapsed) * 48 / 60,
            'initial8GameMinutesAtHistoricalMean': statistics.mean(elapsed) * 8 / 60,
            'planningRangeMinutes': [60, 120],
            'note': 'Empirical planning range, not a statistical prediction interval. Long games or contention can exceed it.',
        },
    }


def prepare_plan():
    binary = ROOT / SNAPSHOT / 'reference/assets/obscuro'
    actual_sha = hashlib.sha256(binary.read_bytes()).hexdigest()
    if actual_sha != CHAMPION_SHA:
        raise ValueError('Frozen champion binary changed')
    manifest = json.loads((ROOT / SNAPSHOT / 'snapshot.json').read_text())
    if manifest['files']['reference/assets/obscuro'] != CHAMPION_SHA:
        raise ValueError('Champion binary differs from its snapshot manifest')
    runtime_hashes = {name: manifest['files'][f'reference/assets/{name}']
                      for name in ('obscuro', 'stockfish14', 'libfogbelief.so')}
    for name, expected in runtime_hashes.items():
        if hashlib.sha256((ROOT / SNAPSHOT / 'reference/assets' / name).read_bytes()).hexdigest() != expected:
            raise ValueError(f'Frozen runtime changed: {name}')
    jobs = []
    for i, seed in enumerate(SEEDS):
        for target in ([64, 128] if i % 2 == 0 else [128, 64]):
            name = f'root-budget-{target}-{seed}'
            args = ['--candidate', 'research', '--opponent', 'research',
                    '--candidate-root', SNAPSHOT, '--baseline-root', SNAPSHOT,
                    '--pairs', '1', '--colors', 'both', '--seconds', '1',
                    '--worlds', str(target), '--opponent-worlds', '256',
                    '--capacity', '1000000', '--retained-worlds', '4096',
                    '--base-time', '180', '--increment', '2', '--seed', str(seed),
                    '--opponent-arg=--retained-worlds', '--opponent-arg=4096']
            jobs.append({'name': name, 'variant': f'roots{target}', 'seed': seed,
                         'games': 2, 'args': args,
                         'output': f'results/research-round-2026-10-20/{name}'})
    return {
        'status': 'proposed; requires exclusive compute slot before running',
        'hypothesis': 'Smaller fill targets reduce mandatory root construction and CFR traversal burden enough to improve decisions at the normal search budget.',
        'design': '24 games per root target, 12 fresh paired-color seeds; 64/128 job order alternates each seed. Both competitors use the same immutable native binary.',
        'champion': {'snapshot': SNAPSHOT, 'nativeSha256': CHAMPION_SHA,
                     'runtimeSha256': runtime_hashes,
                     'snapshotRecordedCommit': manifest['commit'], 'snapshotRecordedDirty': manifest['dirty'],
                     'note': 'Pin file hashes; snapshot predates final study commit and was recorded dirty.'},
        'expectedGames': 48,
        'timing': {'searchLoopCeilingSeconds': 1, 'baseSeconds': 180, 'incrementSeconds': 2,
                   'wholeDecisionChargedToClock': True, 'simultaneousTimedGames': 1,
                   'notes': ['Root construction and settlement are outside the one-second loop ceiling.',
                             'Identical loop ceilings do not mean identical CPU per move; report whole-decision costs.']},
        'rootCountSemantics': 'worlds sets a requested actual-history fill target, further throttled by adaptive time estimates. Carried actual-history and off-path roots are retained and can exceed the target.',
        'initialDiagnosticJobs': [job['name'] for job in jobs[:4]],
        'diagnosticDecisionRule': {
            'canStopFor': ['Configuration/hash mismatch', 'Illegal action or protocol bug',
                           'Repeated timeout/deadline regression traceable to the candidate'],
            'cannotStopFor': ['A lucky or unlucky early WDL record', 'Assuming expansions/root measures depth'],
            'inspectBeforeContinuing': ['Actual root and fresh-root distributions', 'Construction and whole-decision timing',
                                       'Fall back/depletion events', 'CFR iterations, expansions and their rates'],
            'note': 'If root distributions barely change, this is a test of the existing fill-target knob, not a demonstrated breadth-depth tradeoff. Finish the preregistered strength screen unless the implementation/resource checks invalidate it.'},
        'screenAdvanceRule': {
            'minimumPointsOf24': 15, 'maximumCandidateForfeits': 0,
            'selection': 'Prefer higher score; if tied prefer lower median whole-decision time. Diagnostic savings alone do not establish strength.',
            'interpretation': 'Exploratory selection only. Lock the chosen configuration before a separate untouched 100-game confirmation and cross-opponent validation.'},
        'reportMetrics': ['W/D/L and points by color and paired seed', 'paired-seed uncertainty interval',
                          'all timeout/protocol losses', 'actual/fresh/carried/off-path root counts',
                          'construction/search/whole-decision seconds', 'CFR iterations and expansions',
                          'fallbacks and belief reductions'],
        'missingDiagnostics': ['No existing direct leaf-depth, root-weight entropy or effective sample-size telemetry; do not infer those from expansion counts.'],
        'jobs': jobs,
    }


def report(analysis, plan):
    fast = analysis['historical64vs256AtPoint15Seconds']
    normal = analysis['historicalUnchangedChampionAtOneSecond']['metrics']
    rows = []
    for label, m in [('64 target, .15s loop', fast['candidate64']),
                     ('256 opponent, .15s loop', fast['opponent256']),
                     ('256 incumbent, 1s loop', normal)]:
        rows.append(f"| {label} | {m['solvedDecisions']} | {m['rootWorlds']['median']:.0f} | "
                    f"{m['rootWorlds']['p90']:.0f} | {m['actualRootsAboveTarget'] / m['solvedDecisions']:.1%} | "
                    f"{m['constructionSeconds']['median']:.3f} | {m['decisionSeconds']['median']:.3f} |")
    runtime = analysis['runtimeForecast']
    return '\n'.join([
        '# Root budget study: proposed screen', '',
        'The current root knob changes the minimum fill target after reusing subtrees. It does not cap the number of roots. Reducing it may save work, but "64 worlds" is not a guarantee that search considers only 64 boards.', '',
        '| Historical cohort | Solved decisions | Median actual roots | P90 actual roots | Above target | Median construction seconds | Median whole-decision seconds |',
        '|---|---:|---:|---:|---:|---:|---:|', *rows, '',
        'These are descriptive measurements from different game trajectories, not controlled position-matched speed comparisons. The .15-second cohort is the old unconfirmed 5–3 screen. The one-second cohort uses only unchanged incumbent-side metrics from 12 games against continuation variants.', '',
        'SearchSeconds includes root construction and settlement; the --seconds flag limits the main search loop. Expansions include mandatory root expansion. Neither expansions/root nor CFR iteration count measures tree depth. Current logs have no direct depth or effective weighted-root-count measurement.', '',
        f"The unchanged incumbent at one second had {normal['fallbackDecisions']}/{normal['decisions']} fallback decisions, and {normal['noFreshRoots']}/{normal['solvedDecisions']} solved decisions added no fresh roots. Reuse can therefore dominate the nominal target.", '',
        '## Frozen screen', '',
        f"Both variants and the opponent use `{SNAPSHOT}` and native SHA256 `{CHAMPION_SHA}`. The opponent stays at 256 roots. Candidate targets are 64 and 128; each receives 24 games across seeds 41001–41012 and both colors. The candidate order alternates by seed. Both have the normal one-second loop ceiling and official 180+2 clocks, and all decision time is charged.", '',
        'The first four jobs (eight games) are a resource/mechanism diagnostic within the predeclared screen. Check that the root-count distributions actually change and inspect construction cost, full decision time and fallbacks. Stop early for an invalid configuration, protocol fault or demonstrated timeout regression; early WDL is too noisy for strength selection.', '',
        'A candidate advances only with at least 15/24 points and no forfeits. This is an exploratory selection threshold. A selected configuration must then be locked and evaluated on the agreed untouched 100-game confirmation and other opponent styles. No champion promotion follows this screen alone.', '',
        f"Twelve prior normal-budget games averaged {runtime['secondsPerGame']['mean']:.1f} seconds per game (median {runtime['secondsPerGame']['median']:.1f}, maximum {runtime['secondsPerGame']['maximum']:.1f}). Forecast: {runtime['full48GameMinutesAtHistoricalMean']:.1f} minutes of exclusive compute for 48 games; plan for 60–120 minutes. The eight-game diagnostic is about {runtime['initial8GameMinutesAtHistoricalMean']:.1f} minutes. These are planning estimates, not confidence limits.", '',
        '## Interpretation and next diagnostic', '',
        'A useful reduced diagnostic can eliminate broken or resource-unsafe configurations, but cannot establish strength. If the target does not materially change actual root breadth, the next experiment would need a separately designed reuse cap or a fixed-total-decision-budget allocation policy. Both would change more than the present knob and should be tested independently.', '',
        'For a convincing deeper-search mechanism claim, add direct instrumentation in a later isolated build: reach-weighted leaf depth, root prior/gadget effective sample size, fresh-root versus carried-root expansion time, and a count of expanded nodes beyond each ply. All configurations would need the identical instrumentation.', '',
        'Files: `root-budget-plan.json` is executable by the existing match-plan runner after the coordinator grants the compute slot. `root-budget-historical.json` contains the source paths and full metrics. This design report was generated before execution; live progress is recorded separately in `root-budget-progress.json` and `root-budget-run.log`.', '',
    ])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=STUDY)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    analysis, plan = historical_analysis(), prepare_plan()
    for name, data in [('historical', analysis), ('plan', plan)]:
        (args.output / f'root-budget-{name}.json').write_text(json.dumps(data, indent=2) + '\n')
    (args.output / 'root-budget-report.md').write_text(report(analysis, plan))
    print(json.dumps({'plan': str(args.output / 'root-budget-plan.json'),
                      'expectedGames': plan['expectedGames'],
                      'runtimeForecast': analysis['runtimeForecast']}, indent=2))


if __name__ == '__main__':
    main()
