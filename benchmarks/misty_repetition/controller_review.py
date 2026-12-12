"""Independent, read-only audit of controller qualification and failed prefill."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_reachability.local import save, sha


def read(path):
    return json.loads(Path(path).read_text())


def review(path, failed_prefill=False):
    plan = read(path)
    out = ROOT / plan['output']
    assert read(out / 'protocol.json') == plan
    progress = read(out / 'progress.json')
    assert progress['active'] is None
    assert progress['status'] == ('failed; preserve evidence' if failed_prefill else 'completed')
    expected = (['overlay'] if failed_prefill else []) + ['prepare', 'contracts']
    modes = ['parent', 'off', 'passive', 'on'] if failed_prefill else ['parent', 'off', 'on']
    expected += [c['id'] + '-' + m for c in plan['cases'] for m in modes]
    if not failed_prefill:
        expected += ['checkpoint-one', 'checkpoint-cancel']
    assert [a['id'] for a in progress['attempts']] == expected
    for attempt in progress['attempts']:
        assert attempt['status'] == 'completed' and attempt['returncode'] == 0
        assert attempt['error'] is None and attempt['peakRssBytes'] <= 6 * 1024**3
    for name, digest in plan['hashes'].items():
        assert sha(ROOT / name) == digest, name
    private = read(out / 'private-seal.json')
    assert private['refereeTruthInputs'] is False and len(private['cases']) == 4
    for item, spec in zip(private['cases'], plan['cases'], strict=True):
        assert sha(ROOT / item['path']) == item['sha256']
        case = read(ROOT / item['path'])
        assert set(case) == {'id', 'side', 'ply', 'observations', 'ownMoves'}
        assert case['id'] == spec['id'] and case['ply'] == spec['ply']
        assert len(case['observations']) == spec['ply'] + 1
        assert all(len(s) == 64 and set(s) <= set('?-PNBRQKpnbrqk') for s in case['observations'])
    cases = []
    for spec in plan['cases']:
        rows = {m: read(out / (spec['id'] + '-' + m) / 'result.json') for m in modes}
        assert all(r['passed'] and r['realStockfish'] and r['newGames'] == 0 for r in rows.values())
        assert rows['parent']['fingerprint'] == rows['off']['fingerprint']
        if spec['expectNoChange']:
            assert rows['off']['fingerprint'] == rows['on']['fingerprint']
        for m in modes:
            row = read(out / (spec['id'] + '-' + m) / 'decision.json')
            assert row['error'] is None and row['source'] == 'search'
            assert row['decisionSeconds'] <= row['budgetSeconds'] + .1
            assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
            assert row['endpoint'] == spec['ply']
        on = rows['on']
        assert on['repetition']['committedMove'] == on['fingerprint']['move']
        cases.append(dict(id=spec['id'],offParity=True,
            moves={m: r['fingerprint']['move'] for m, r in rows.items()},
            drawMoveValues={m: r['fingerprint']['values'].get('d6d4') for m, r in rows.items()},
            markedDrawNodes=len(on['repetition']['markedNodes']),prefill=on.get('prefill')))
    if failed_prefill:
        assert not (out / 'gate.json').exists()
        assert progress['error'] == 'AssertionError()'
        generated = read(out / 'generated-source.json')
        assert generated['protocolSha256'] == sha(path)
        for name, digest in generated['hashes'].items():
            assert sha(ROOT / name) == digest
        target = cases[-1]
        assert target['drawMoveValues']['passive'] <= .5
        assert target['drawMoveValues']['on'] > .05
        assert 'd6d4' in target['prefill']['expandedActions']
        assert target['prefill']['newDrawNodes'] >= 1
    else:
        gate = read(out / 'gate.json')
        assert gate['passed'] and gate['interruptedPolicyPreserved']
        for name, digest in gate['resultHashes'].items():
            assert sha(out / name) == digest
        one = read(out / 'checkpoint-one/result.json')
        cancelled = read(out / 'checkpoint-cancel/result.json')
        assert one['fingerprint'] == cancelled['fingerprint']
        assert read(out / 'checkpoint-cancel/decision.json')['searchInterrupted']
    return dict(passed=True,checkedAt=datetime.now(timezone.utc).isoformat(),
        protocol=str(path.relative_to(ROOT)),protocolSha256=sha(path),
        experimentGatePassed=not failed_prefill,completedStages=len(expected),cases=cases,
        preparationOutsideTurnBudget=True,fullUnpreparedTimingTested=False,
        linuxValidated=False,newGames=0,strengthEvidence=False,defaultChanged=False,
        interruptionTested=not failed_prefill,
        resultHashes={str(f.relative_to(ROOT)):sha(f) for f in out.rglob('result.json')},
        limit='Audit pass validates the evidence, not playing strength or a failed experiment gate.')


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);p.add_argument('--failed-prefill',action='store_true')
    a=p.parse_args();assert not a.output.exists()
    result=review(a.plan.resolve(),a.failed_prefill);save(a.output,result)
    print(json.dumps({k:result[k] for k in ['passed','experimentGatePassed','completedStages','newGames']}))


if __name__ == '__main__':
    main()
