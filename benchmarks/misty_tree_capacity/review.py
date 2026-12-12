"""Read terminal evidence, not a second experiment or gate amendment."""
from datetime import datetime, timezone
import argparse
import json
from pathlib import Path
from statistics import median
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_reachability.local import sha, save


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    base = ROOT/plan['output']
    with compute_slot('tree-capacity terminal evidence audit'):
        progress = json.loads((base/'progress.json').read_text())
        assert progress['status'] == 'completed' and len(progress['attempts']) == 89
        assert all(a['status'] == 'completed' and a['returncode'] == 0 and a['error'] is None for a in progress['attempts'])
        for path, digest in plan['hashes'].items():
            assert sha(ROOT/path) == digest, path
        overlay = json.loads((ROOT/plan['overlayManifest']).read_text())
        for path, digest in overlay['hashes'].items():
            assert sha(path) == digest, path
        manifest = json.loads((ROOT/plan['manifest']).read_text())
        for path, digest in manifest['nativeModuleHashes'].items():
            assert sha(path) == digest, path
        export = json.loads((base/'export/result.json').read_text())
        groups = json.loads((base/'comparisons.json').read_text())
        assert not groups['partial'] and len(groups['groups']) == len(export['cases']) == 28
        records = {a:[] for a in ['parent', 'deep8', 'deep32']}
        comparisons = []
        for index, case in enumerate(export['cases']):
            feature = base/'export'/(case['id']+'.json')
            assert sha(feature) == case['sha256']
            private = json.loads(feature.read_text())
            assert len(private['observations']) == private['ply']+1
            assert all(int(ply) < private['ply'] for ply in private['ownMoves'])
            rows, results = {}, {}
            for arm in records:
                folder = base/f'case-{index:02}-{arm}'
                result = json.loads((folder/'result.json').read_text())
                row = json.loads((folder/'decision.json').read_text())
                assert result['passed'] and result['before']['inputSha256'] == case['sha256']
                assert row['snapshot'] == result['before']['relativeSnapshot']
                assert row['move'] in result['before']['legal']
                assert row['decisionSeconds'] <= row['budgetSeconds']+.1
                assert row['treeNodes'] <= (32768 if arm == 'deep32' else 8192)
                assert not row['uci']['pending'] and not row['uci']['hardKills'] and not row['uci']['restarts']
                assert all(g['completed'] or g['input'] == g['output'] for g in row['guards'])
                records[arm].append(dict(row=row, result=result))
                rows[arm], results[arm] = row, result
            assert all(r['before'] == results['parent']['before'] for r in results.values())
            assert all(r['roots'] == rows['parent']['roots'] for r in rows.values())
            exposures = {}
            for arm, row in rows.items():
                guard = row['kingGuard']
                if row['source'] == 'book':
                    exposures[arm] = None
                    continue
                assert guard['completed']
                counts = guard['counts']
                # Guard sample should be a census of this <=256 diagnostic pool.
                assert guard['worlds'] == case['worlds']
                assert set(counts) == set(results[arm]['before']['legal'])
                assert all(v[0] == case['worlds'] for v in counts.values())
                exposures[arm] = counts[row['move']][1]/case['worlds']
            comparisons.append(dict(case=case['id'], worlds=case['worlds'],
                moves={a:r['move'] for a,r in rows.items()}, sampledSupportKingExposure=exposures))
        summary = {}
        for arm, entries in records.items():
            summary[arm] = dict(decisions=len(entries), books=sum(e['row']['source']=='book' for e in entries),
                medianSeconds=median(e['row']['decisionSeconds'] for e in entries),
                medianNodes=median(e['row']['treeNodes'] for e in entries),
                medianIterations=median(e['row']['iterations'] for e in entries),
                medianExpandedDepth=median(e['result']['observed']['maxExpandedDepth'] for e in entries if e['result']['observed']),
                incompleteGuardDecisions=sum(e['row']['guardIncomplete'] for e in entries),
                completedKingGuards=sum(bool(e['row']['kingGuard']) and e['row']['kingGuard']['completed'] for e in entries),
                emergencyDecisions=sum(e['row']['source']=='emergency' for e in entries))
        gate = json.loads((base/'gate.json').read_text())
        result = dict(passed=True, completedAt=datetime.now(timezone.utc).isoformat(),
            protocolSha256=sha(args.plan), mechanismGate=gate,
            sourcePins=len(plan['hashes']), overlayFiles=len(overlay['hashes']),
            peakRssBytes=max(a['peakRssBytes'] for a in progress['attempts']),
            summary=summary, comparisons=comparisons,
            moveDifferences32vs8=sum(c['moves']['deep32']!=c['moves']['deep8'] for c in comparisons),
            moveDifferences32vsParent=sum(c['moves']['deep32']!=c['moves']['parent'] for c in comparisons),
            evidenceHashes={str(p.relative_to(base)):sha(p) for p in base.rglob('*.json') if 'source-snapshot' not in p.parts},
            strengthEvidence=False, gamesAuthorized=False,
            limitations=['Re-rooted <=256 private sample, not full historical belief',
                'All contexts from only two capped diagnostic games',
                'No referee truth or future observation used',
                'King exposure is uniform on saved support, not real-world probability',
                'No usefulness or game-strength conclusion from more nodes'])
        args.output.mkdir(parents=True, exist_ok=False)
        save(args.output/'completion.json', result)
        print(json.dumps({k:v for k,v in result.items() if k in ('passed','summary','peakRssBytes','moveDifferences32vs8','moveDifferences32vsParent')}))


if __name__ == '__main__':
    main()
