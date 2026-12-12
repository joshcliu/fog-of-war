"""Audit completed local composition evidence without rerunning decisions."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_reachability.local import save, sha
from benchmarks.misty_tree_capacity.safety import audit


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    base = ROOT/plan['output']
    with compute_slot('capacity-early terminal evidence audit'):
        args.output.mkdir(parents=True, exist_ok=False)
        progress = json.loads((base/'progress.json').read_text())
        assert progress['status'] == 'completed' and len(progress['attempts']) == 21
        assert all(a['status'] == 'completed' and a['returncode'] == 0 and a['error'] is None
                   for a in progress['attempts'])
        for path, digest in plan['hashes'].items():
            assert sha(ROOT/path) == digest, path
        manifest = json.loads((ROOT/plan['manifest']).read_text())
        overlay = json.loads((ROOT/plan['overlayManifest']).read_text())
        for path, digest in {**manifest['nativeModuleHashes'], **overlay['hashes']}.items():
            assert sha(path) == digest, path
        mechanism = json.loads((base/'mechanism-gate.json').read_text())
        assert mechanism['passed'] and len(mechanism['groups']) == len(plan['cases']) == 4
        repaired = 0
        for index, case in enumerate(plan['cases']):
            results = {}
            for arm in ('parent', 'large', 'early', 'both'):
                folder = base/f'case-{index}-{arm}'
                result = json.loads((folder/'result.json').read_text())
                row = json.loads((folder/'decision.json').read_text())
                assert result['passed'] and result['before']['inputSha256'] == sha(ROOT/case['feature'])
                assert row['snapshot'] == result['before']['snapshot']
                assert row['move'] == result['move'] and row['move'] in result['before']['legal']
                assert row['decisionSeconds'] <= row['budgetSeconds']+.1
                assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
                if arm in ('early', 'both'):
                    guard = row['kingGuard']
                    assert guard['completed'] and guard['computedBeforeSearch']
                    assert guard['endpoint'] == row['endpoint'] and guard['digest'] == row['digest']
                    assert set(guard['counts']) == set(result['before']['legal'])
                results[arm] = result
            assert all(r['before'] == results['parent']['before'] and r['roots'] == results['parent']['roots']
                       for r in results.values())
            repaired += not results['large']['kingComplete'] and results['both']['kingComplete']
        assert repaired >= 1
        games, emergencies = [], []
        for spec in plan['games']:
            label = f"{spec['stage']}-{spec['seed']}-{spec['color']}"
            folder = base/label
            replay = json.loads((folder/'replay.json').read_text())
            groups = [[json.loads(s) for s in (folder/name).read_text().splitlines()]
                      for name in ('candidate.jsonl', 'parent.jsonl')]
            sides = [spec['color'], 'black' if spec['color'] == 'white' else 'white']
            audit(replay, dict(zip(sides, groups)), dict(zip(sides, (32768, 8192))), spec)
            for role, rows in zip(('candidate', 'control'), groups):
                for row in rows:
                    assert row['uci']['hardKills'] == row['uci']['restarts'] == 0
                    if row['source'] == 'emergency':
                        emergencies.append(dict(game=label, role=role, ply=row['ply'], move=row['move'],
                            complete=row['enumerationComplete'], current=row['snapshot']['size'],
                            seconds=row['decisionSeconds'], allowance=row['budgetSeconds']))
                    elif row['source'] != 'book':
                        assert row['kingGuard']['completed'] and row['kingGuard']['computedBeforeSearch']
            summary = json.loads((folder/'result.json').read_text())
            assert summary['passed'] and summary['plies'] == len(replay['frames'])-1
            assert summary['emergencies'] == [sum(r['source']=='emergency' for r in rows) for rows in groups]
            games.append(dict(id=label, **summary))
        assert all(e['current'] == 0 and not e['complete'] for e in emergencies)
        gate = json.loads((base/'gate.json').read_text())
        assert gate['passed'] and gate['processes'] == 21 and not gate['strengthEvidence']
        result = dict(passed=True, checkedAt=datetime.now(timezone.utc).isoformat(),
            protocolSha256=sha(args.plan), processes=21, sourcePins=len(plan['hashes']),
            overlayFiles=len(overlay['hashes']), repairedContexts=repaired,
            peakRssBytes=max(a['peakRssBytes'] for a in progress['attempts']),
            games=games, emergencies=emergencies, strengthEvidence=False, linuxValidated=False,
            evidenceHashes={str(p.relative_to(base)):sha(p) for p in base.rglob('*')
                if p.is_file() and p.suffix in ('.json', '.jsonl') and 'source-snapshot' not in p.parts})
        save(args.output/'completion.json', result)
        print(json.dumps({k:v for k,v in result.items() if k not in ('evidenceHashes', 'games')}))


if __name__ == '__main__':
    main()
