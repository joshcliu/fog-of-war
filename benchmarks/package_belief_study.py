"""Archive completed experiments, full replays, diagnostics, and frozen sources."""
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'benchmarks')]
from analyze_games import analyze, read_metrics
from reference_match import summary

BATCHES = {
    'baseline': ('belief-study-baseline-11001', 8),
    'kingRoots': ('belief-study-king-roots-12001', 8),
    'kingRetentionScreen': ('belief-study-king-retention-12001', 8),
    'riskGuard': ('belief-study-risk-guard-12001', 8),
    'roots64': ('belief-study-roots64-12001', 8),
    'kingRetentionConfirmation': ('belief-study-retention-confirm-13001', 24),
    'clockRetention': ('belief-study-clock-retention-14001', 4),
    'clockGuard': ('belief-study-clock-guard-14001', 4),
    'queenProbeOpening': ('belief-study-queen-probe-15001', 4),
    'openingControl': ('belief-study-opening-control-15001', 4),
}


def main():
    archive = {'batches': {}, 'frozenSources': {}, 'diagnostics': {}}
    concise = {'batches': {}}
    for name, (folder, expected) in BATCHES.items():
        directory = ROOT / 'results' / folder
        study = json.loads((directory / 'summary.json').read_text())
        if len(study['games']) != expected:
            raise ValueError(f'{name}: expected {expected} completed games')
        for game in study['games']:
            game['fullReplay'] = json.loads((directory / game['replay']).read_text())
            game['opponentMetrics'] = read_metrics(
                directory / f'{game["seed"]}-{game["color"]}-opponent-metrics.jsonl')
        forensic = analyze(directory)
        metric_rows = [m for g in study['games'] for m in g['metrics']]
        details = {
            'decisions': len(metric_rows),
            'fallbackDecisions': sum(m.get('fallback', False) for m in metric_rows),
            'riskOverrides': sum(m.get('riskOverride', False) for m in metric_rows),
            'riskAudits': sum('riskSampleSize' in m for m in metric_rows),
            'riskAuditAborts': sum(m.get('riskAuditAborted', False) for m in metric_rows),
            'openingOverrides': sum(m.get('openingOverride', False) for m in metric_rows),
            'candidateWinsByPly4': sum(g['score'] == 1 and g['plies'] <= 4 for g in study['games']),
            'maxRiskAuditSeconds': max((m.get('riskAuditSeconds', 0) for m in metric_rows), default=0),
            'maxDecisionSeconds': max((m.get('decisionSeconds', 0) for m in metric_rows), default=0),
            'gamesWithReduction': sum(any(m.get('reductions', 0) for m in g['metrics']) for g in study['games']),
            'candidateFailures': sum(g['failure'] == g['color'] for g in study['games']),
            'opponentFailures': sum(g['failure'] is not None and g['failure'] != g['color'] for g in study['games']),
        }
        concise['batches'][name] = {
            **study['summary'], **details, 'forensics': forensic['forensicSummary'],
            'sourceDirectory': folder,
        }
        archive['batches'][name] = {'study': study, 'forensics': forensic}
    confirmation = archive['batches']['kingRetentionConfirmation']['study']['games']
    concise['confirmationSensitivityExcludingFirstThreePairs'] = summary(
        [g for g in confirmation if g['seed'] not in (13001, 13002, 13003)])
    for folder in ('frozen-2c28db3', 'frozen-king-v1', 'frozen-guard-v1', 'frozen-opening-v1'):
        path = ROOT / 'results' / folder
        archive['frozenSources'][folder] = {
            'snapshot': json.loads((path / 'snapshot.json').read_text()),
            'source': {str(p.relative_to(path)): p.read_text() for p in path.rglob('*')
                       if p.suffix in ('.py', '.cpp', '.hpp')},
            'buildManifest': json.loads((path / 'reference/assets/obscuro-manifest.json').read_text()),
        }
    diagnostic_names = (
        'belief-study-baseline-beliefs-v2.json', 'belief-study-default-equivalence.json',
        'belief-study-retention-audit.json', 'belief-study-retention-audit-expanded.json',
        'belief-study-confirmation-plan.json', 'belief-study-load-note.json',
    )
    for filename in diagnostic_names:
        archive['diagnostics'][filename] = json.loads((ROOT / 'results' / filename).read_text())
    for filename in diagnostic_names[2:4]:
        rows = archive['diagnostics'][filename]['records']
        if len(rows) != 48:
            raise ValueError(f'Incomplete matched-history audit: {filename}')
        concise[filename] = {
            mode: {
                'runs': len(subset := [r for r in rows if r['mode'] == mode]),
                'completed': sum(r['returncode'] == 0 for r in subset),
                'everMissingTruth': sum(r['firstMissingTruth'] is not None for r in subset),
                'observations': sum(r['observations'] for r in subset),
                'trueStatePresent': sum(r['trueStatePresent'] for r in subset),
            } for mode in ('uniform', 'king')
        }
    archive['verification'] = {
        name: (ROOT / 'results' / name).read_text()
        for name in ('belief-study-final-tests.log', 'belief-study-ubsan.log')
    }
    archive['finalSourceSha256'] = {
        str(p.relative_to(ROOT)): hashlib.sha256(p.read_bytes()).hexdigest()
        for folder in ('native', 'benchmarks')
        for p in (ROOT / folder).iterdir() if p.suffix in ('.cpp', '.hpp', '.py')
    }
    destination = ROOT / 'benchmarks/studies/belief-sampling-2026-10-20'
    packed = gzip.compress(json.dumps(archive, separators=(',', ':')).encode(), mtime=0)
    destination.with_suffix('.json.gz').write_bytes(packed)
    concise['archiveSha256'] = hashlib.sha256(packed).hexdigest()
    concise['archive'] = destination.with_suffix('.json.gz').name
    concise['totalGames'] = sum(s['games'] for s in concise['batches'].values())
    destination.with_suffix('.json').write_text(json.dumps(concise, indent=2) + '\n')
    print(json.dumps(concise, indent=2))


if __name__ == '__main__':
    main()
