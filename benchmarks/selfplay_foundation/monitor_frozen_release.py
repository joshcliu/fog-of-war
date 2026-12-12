"""Read-only audit of closed neural-versus-frozen-release games."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.selfplay_foundation.audit_wire import audit_game


def read(p): return json.loads(Path(p).read_text())
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True); args = parser.parse_args()
    plan = read(args.plan); root = ROOT / plan['output']; progress = read(root / 'progress.json')
    assert sha(args.plan) == sha(root / 'protocol.json')
    for path, digest in plan['hashes'].items(): assert sha(ROOT / path) == digest, path
    package = ROOT / plan['opponent']['root'] / 'package-manifest.json'
    assert sha(package) == plan['opponent']['manifestSha256']
    assert sha(root / 'environment.txt') == plan['runtimeFreezeSha256']
    specs = {g['id']:g for g in plan['games']}
    report = dict(checkedAt=datetime.now(timezone.utc).isoformat(), planSha256=sha(args.plan),
        sourcePinsVerified=len(plan['hashes']), progressStatus=progress['status'],
        partial=True, modelCalls=0, engineCalls=0, closedGames=[], evidenceHashes={},
        attempts=progress['attempts'], active=progress['active'],
        unverifiedRecordedGames=[], promotion=False)
    for game in progress['games']:
        folder = root / game['id']; spec = specs[game['id']]
        assert all(game[k] == v for k,v in spec.items())
        if not game.get('auditPassed') or not (folder / 'audit.json').exists():
            report['unverifiedRecordedGames'].append(game); continue
        replay = read(folder / 'replay.json'); isolation = read(folder / 'isolation.json')
        assert replay['timeControl'] == dict(baseSeconds=plan['baseSeconds'], incrementSeconds=plan['incrementSeconds'])
        audit = audit_game(replay, spec['white'], plan['modelSha256'], isolation)
        assert audit == read(folder / 'audit.json') and audit['score'] == game['score']
        metrics = [json.loads(s) for s in (folder / 'opponent-metrics.jsonl').read_text().splitlines() if s.strip()]
        plies = list(range(1 if spec['white'] else 0, len(replay['frames'])-1, 2))
        assert [m['ply'] for m in metrics] == plies
        assert [m['move'] for m in metrics] == [replay['frames'][p+1]['move'] for p in plies]
        sources = dict(Counter(m['source'] for m in metrics))
        assert sources == game['opponentDecisionSources']
        report['closedGames'].append(dict(**game, privateAudit=audit,
            opponentErrors=[dict(ply=m['ply'],error=m['error']) for m in metrics if m['error']]))
        for name in ('replay.json','isolation.json','opponent-metrics.jsonl','commands.json','audit.json'):
            path = folder / name; report['evidenceHashes'][str(path.relative_to(ROOT))] = sha(path)
    count = len(report['closedGames']); points = sum(g['score'] for g in report['closedGames'])
    report.update(passed=True, auditedGames=count, points=points,
        privateDecisions=sum(g['privateAudit']['privateDecisions'] for g in report['closedGames']),
        failuresRecorded=[g for g in progress['games'] if g.get('failure')],
        infrastructureError=progress.get('error'),
        interpretation='Closed clocked games only. Partial scores do not establish strength; unverified attempts and failures remain separate and cannot be discarded.')
    if (root / 'gate.json').exists():
        gate = read(root / 'gate.json'); report['gate'] = gate
        report['partial'] = not gate.get('completed',False)
        if gate.get('completed'):
            assert count == 24 and not report['unverifiedRecordedGames'] and not report['failuresRecorded']
            assert gate['points'] == points and gate['advanced'] == (points >= 15)
    with args.output.open('x') as f: json.dump(report,f,indent=2); f.write('\n')
    print(json.dumps({k:report[k] for k in ['passed','partial','auditedGames','points','privateDecisions','failuresRecorded','infrastructureError']}))


if __name__ == '__main__': main()
