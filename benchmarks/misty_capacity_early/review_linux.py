"""Independent terminal Linux preflight audit; no engines or new games."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.run_depth_eval import verify_files
from benchmarks.sketch5_parallel import save, sha
from benchmarks.misty_belief_rules_audit.locate import completed_absent
from benchmarks.misty_tree_capacity.safety import audit
from benchmarks.misty_deep_refinement.adapter import REQUIRED


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    assert sys.platform == 'linux'
    plan = json.loads(args.plan.read_text())
    base = ROOT/plan['output']
    with compute_slot('capacity-early independent Linux review'):
        completed_absent(plan['id'])
        args.output.mkdir(parents=True, exist_ok=False)
        verify_files(plan)
        manifest = json.loads((ROOT/plan['manifest']).read_text())
        identity = json.loads((base/'candidate-identity.json').read_text())
        verify_files(manifest)
        verify_files(dict(expectedFilesSha256=identity['candidateFiles']))
        assert identity['flags'] == plan['candidateFlags'] and not identity['defaultChanged']
        assert json.loads((base/'protocol.json').read_text()) == plan
        gate = json.loads((base/'gate.json').read_text())
        progress = json.loads((base/'progress.json').read_text())
        assert gate['passed'] and gate['protocolSha256'] == sha(args.plan)
        assert gate['identitySha256'] == sha(base/'candidate-identity.json')
        assert progress['status'] == 'complete; no strength games authorized' and progress['active'] is None
        assert len(progress['attempts']) == gate['processes'] == 31
        assert all(a['status']=='completed' and a['returncode']==0 and a['peakProcessTreeRssBytes']<6*1024**3
                   for a in progress['attempts'])
        expected = ['build', 'structural', 'contracts']
        for seed in plan['paritySeeds']:
            results = {}
            for arm in ('parent','off'):
                label = f'parity-{seed}-{arm}'
                expected.append(label)
                results[arm] = json.loads((base/label/'result.json').read_text())
                assert results[arm]['passed']
            assert results['parent']['fingerprint'] == results['off']['fingerprint']
        for index, case in enumerate(plan['cases']):
            arms = ['parent','large','early','both']
            results = {}
            for arm in arms[index%4:]+arms[:index%4]:
                label = f'case-{index}-{arm}'
                expected.append(label)
                result = json.loads((base/label/'result.json').read_text())
                row = json.loads((base/label/'decision.json').read_text())
                assert result['passed'] and result['before']['inputSha256'] == sha(ROOT/case['feature'])
                assert row['snapshot'] == result['before']['snapshot']
                assert row['move'] in result['before']['legal']
                assert 0 < row['virtualBytes'] < 6*1024**3
                assert row['treeNodes'] <= (32768 if arm in ('large','both') else 8192)
                if arm in ('early','both'):
                    assert row['kingGuard']['completed'] and row['kingGuard']['computedBeforeSearch']
                results[arm] = result
            assert all(r['before'] == results['parent']['before'] and r['roots'] == results['parent']['roots']
                       for r in results.values())
        summaries = []
        for spec in plan['games']:
            label = f"{spec['stage']}-{spec['seed']}-{spec['color']}"
            expected.append(label)
            folder = base/label
            replay = json.loads((folder/'replay.json').read_text())
            paths = [folder/'candidate.jsonl', folder/'parent.jsonl']
            groups = [[json.loads(s) for s in path.read_text().splitlines()] for path in paths]
            sides = [spec['color'], 'black' if spec['color']=='white' else 'white']
            audit(replay, dict(zip(sides, groups)), dict(zip(sides, (32768,8192))), spec)
            commands = [[manifest['python'], str(ROOT/'benchmarks/misty_capacity_early/adapter.py'),
                '--early-king-guard', *(['--large-tree','--source',str(ROOT/plan['overlay'])] if i==0 else []),
                *REQUIRED, '--seed', str(spec['seed']+1000000*i), '--stockfish', manifest['stockfish'],
                '--metrics', str(path)] for i,path in enumerate(paths)]
            assert json.loads((folder/'commands.json').read_text()) == (commands if spec['color']=='white' else commands[::-1])
            for rows in groups:
                for row in rows:
                    assert 0 < row['virtualBytes'] < 6*1024**3
                    assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
                    if row['source'] not in ('book','emergency'):
                        assert row['kingGuard']['completed'] and row['kingGuard']['computedBeforeSearch']
            summary = json.loads((folder/'result.json').read_text())
            assert summary['passed'] and summary['result'] == replay['result']
            assert summary['emergencies'] == [sum(r['source']=='emergency' for r in rows) for rows in groups]
            assert summary['candidateLargeTrees'] == sum(r['treeNodes']>8192 for r in groups[0])
            if spec['stage']=='normal': assert summary['candidateLargeTrees'] > 0
            summaries.append(dict(spec=spec, result=summary))
        assert expected == [a['id'] for a in progress['attempts']]
        evidence = {str(p.relative_to(ROOT)):sha(p) for p in base.rglob('*')
                    if p.is_file() and p.suffix in ('.json','.jsonl')}
        report = dict(passed=True, checkedAt=datetime.now(timezone.utc).isoformat(),
            protocolSha256=sha(args.plan), gateSha256=sha(base/'gate.json'),
            identitySha256=sha(base/'candidate-identity.json'), processes=31, safetyGames=summaries,
            evidenceHashes=evidence, sourcePins=len(plan['expectedFilesSha256']),
            strengthEvidence=False, confirmationPassed=False, promotion=False)
        save(args.output/'completion.json', report)
        print(json.dumps(dict(passed=True, processes=31, safetyGames=8, strengthEvidence=False)))


if __name__ == '__main__':
    main()
