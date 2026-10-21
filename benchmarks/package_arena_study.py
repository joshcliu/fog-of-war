"""Archive public scouting evidence and any completed local opening experiments."""
import argparse
import gzip
import hashlib
import json
from pathlib import Path

from summarize_opening_plan import summarize

ROOT = Path(__file__).resolve().parents[1]


def sha(data):
    return hashlib.sha256(data).hexdigest()


def package(scout, plans, output):
    public_hashes = json.loads((scout / 'replay-hashes.json').read_text())
    public = {}
    for gid, expected in public_hashes.items():
        data = (scout / 'replays' / f'{gid}.json').read_bytes()
        if sha(data) != expected:
            raise ValueError('Public replay changed: ' + gid)
        public[gid] = json.loads(data)
    studies, snapshots = [], {}
    for plan_path in plans:
        report = summarize(plan_path)
        batches = []
        for job in report['plan']['jobs']:
            directory = ROOT / job['output']
            batch = json.loads((directory / 'summary.json').read_text())
            for field in ('candidate_root', 'baseline_root'):
                snapshot = Path(batch['config'][field])
                if not snapshot.is_absolute():
                    snapshot = ROOT / snapshot
                key = snapshot.name
                if key not in snapshots:
                    provenance = json.loads((snapshot / 'snapshot.json').read_text())
                    for name, expected in provenance['files'].items():
                        if sha((snapshot / name).read_bytes()) != expected:
                            raise ValueError('Snapshot changed: ' + name)
                    sources = {name: (snapshot / name).read_text() for name in provenance['files']
                               if Path(name).suffix in ('.cpp', '.hpp', '.py', '.json')}
                    snapshots[key] = {'manifest': provenance, 'sources': sources}
                binary_field = 'cppSha256' if field == 'candidate_root' else 'opponentCppSha256'
                if batch['config'][binary_field] != snapshots[key]['manifest']['files']['reference/assets/obscuro']:
                    raise ValueError('Batch binary differs from its snapshot')
            batches.append({'job': job, 'summary': batch,
                            'replays': {g['replay']: json.loads((directory / g['replay']).read_text())
                                        for g in batch['games']},
                            'opponentMetrics': {p.name: [json.loads(line) for line in p.read_text().splitlines()]
                                                for p in directory.glob('*opponent-metrics.jsonl')}})
        studies.append({'report': report, 'batches': batches})
    source_paths = ['benchmarks/arena_scout.py', 'benchmarks/arena_scout_delta.py',
                    'benchmarks/analyze_arena.py', 'benchmarks/arena_scout_metrics.py',
                    'benchmarks/summarize_opening_plan.py', 'benchmarks/package_arena_study.py',
                    'benchmarks/audit_arena_cases.py',
                    'vendor/mit-starter/referee.py']
    payload = {'schema': 1, 'selection': json.loads((scout / 'selection.json').read_text()),
               'analysis': json.loads((scout / 'analysis.json').read_text()),
               'publicReplayHashes': public_hashes, 'publicReplays': public,
               'experiments': studies, 'snapshots': snapshots,
               'analysisSources': {p: (ROOT / p).read_text() for p in source_paths}}
    audit_path = scout / 'belief-audit.json'
    if audit_path.exists():
        payload['beliefAudit'] = json.loads(audit_path.read_text())
    payload['scoutingExtras'] = {
        str(p.relative_to(scout)): json.loads(p.read_text())
        for p in sorted(list((scout / 'pages').glob('*.json')) +
                        [scout / name for name in ('leaderboard.json', 'case-notes.json',
                                                  'scout-metrics.json', 'inspection-ledger.json')])
        if p.exists()
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    data = gzip.compress(json.dumps(payload, separators=(',', ':')).encode(), mtime=0)
    output.write_bytes(data)
    metadata = {'archive': output.name, 'sha256': sha(data), 'bytes': len(data),
                'publicGames': len(public), 'samples': payload['analysis']['samples'],
                'endings': payload['analysis']['endings'],
                'experiments': [s['report'] for s in studies],
                'qualification': 'Public replays and synthetic local games; no team token, email or private opponent code.'}
    output.with_suffix('').write_text(json.dumps(metadata, indent=2) + '\n')
    print(json.dumps({k: metadata[k] for k in ('archive', 'sha256', 'bytes', 'publicGames')}, indent=2))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scout', type=Path, required=True)
    parser.add_argument('--plan', type=Path, action='append', default=[])
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    package(args.scout, args.plan, args.output)
