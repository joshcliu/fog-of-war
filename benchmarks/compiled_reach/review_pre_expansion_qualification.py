"""Independently inspect completed qualification; never execute a bot."""
import argparse
import hashlib
import json
from pathlib import Path
import sys
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_v1_opponents.decision_contract import audit_decision
from benchmarks.submission_composition.study import read, save, sha


def review(path):
    plan = read(path); out = ROOT/plan['output']; result = read(out/'review.json')
    assert result['passed'] and read(out/'protocol.json') == plan
    pins = {str(path.relative_to(ROOT)):sha(path)}
    for n,h in {**plan['hashes'],**plan['remoteHashes']}.items():
        if (ROOT/n).exists():
            assert sha(ROOT/n) == h,n
            pins[n] = h
    decisions = []
    for arm,spec in plan['parents'].items():
        for i,case_path in enumerate(plan['cases']):
            case = read(ROOT/case_path); group = {}
            for mode in ('original','off','on','timed'):
                p = out/arm/f'case-{i:02d}-{mode}.json'; record = read(p)
                pins[str(p.relative_to(ROOT))] = sha(p)
                assert record['passed'] and record['case'] == case_path and record['mode'] == mode
                row = record['turn']; group[mode] = row
                audit_decision(row,case['observations'][-1],case['side'])
                assert row['error'] is None and row['source'] == 'search'
                assert row['ply'] == row['endpoint'] == case['ply']
                assert row['decisionSeconds'] <= row['budgetSeconds']+.05
                assert row['kingGuard']['completed'] and row['kingGuard']['output'] == row['move']
                assert bool((row.get('preExpansionCheckpoint') or {}).get('enabled')) == (mode in ('on','timed'))
                assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
                decisions.append(dict(arm=arm,case=i,mode=mode,move=row['move'],
                    seconds=row['decisionSeconds'],iterations=row['iterations'],nodes=row['treeNodes']))
            original,off,on = (group[k] for k in ('original','off','on'))
            for key in ('move','iterations','treeNodes','roots','currentWorlds'):
                assert original[key] == off[key] == on[key], (arm,i,key)
            for key in ('commits','source'):
                assert original[key] == off[key], (arm,i,key)
            for key in ('completed','counts','values','input','output'):
                assert original['kingGuard'][key] == off['kingGuard'][key], (arm,i,key)
            assert original['kingGuard']['values'] == on['kingGuard']['values']
            keys = ('name','completed','input','output')
            assert [{k:g[k] for k in keys} for g in original['guards']] == [
                {k:g[k] for k in keys} for g in off['guards']]
        for i,case_path in enumerate(plan['cases'][:2]):
            case = read(ROOT/case_path)
            for mode in ('fault_original','fault_on'):
                p = out/arm/f'case-{90+i:02d}-{mode}.json'; record = read(p)
                pins[str(p.relative_to(ROOT))] = sha(p)
                assert record['passed'] and record['completedPasses'] == record['injectedExpansions'] == 1
                row = record['turn']
                assert row['move'] in record['legal'] and row['ply'] == case['ply']
                assert row['decisionSeconds'] <= row['budgetSeconds']+.05
                if mode == 'fault_original':
                    assert row['source'] == 'emergency' and row['iterations'] == 0
                    assert row['error'] == 'injected first post-pass expansion deadline'
                    assert row['anytimeSearch']['checkedMove'] is None
                else:
                    audit_decision(row,case['observations'][-1],case['side'])
                    assert row['error'] is None and row['iterations'] == 1 and row['searchInterrupted']
                    assert row['source'] == 'search'
                    assert row['anytimeSearch']['checkedMove'] == row['move']
                    assert row['anytimeSearch']['checkedEndpoint'] == row['endpoint']
                    assert row['anytimeSearch']['checkedDigest'] == row['digest']
                    assert row['kingGuard']['completed']
                decisions.append(dict(arm=arm,case=i,mode=mode,source=row['source']))
        receipt = result['packages'][arm]; archive = ROOT/receipt['archive']
        assert sha(archive) == receipt['sha256']
        with ZipFile(ROOT/spec['archive']) as old,ZipFile(archive) as new:
            manifest = json.loads(new.read('package-manifest.json'))
            assert manifest['candidate'] == spec['label'] and manifest['preExpansionCheckpoint']
            for n,item in manifest['files'].items():
                data = new.read(n)
                assert len(data) == item['bytes'] and hashlib.sha256(data).hexdigest() == item['sha256'],n
            assert old.namelist() == new.namelist()
            assert sorted(n for n in old.namelist() if old.read(n) != new.read(n)) == receipt['changedFiles']
            for n in new.namelist():
                if n.endswith('.so') or n.endswith('/stockfish'):
                    assert old.read(n) == new.read(n)
            assert b'ENABLE_PRE_EXPANSION_CHECKPOINT = False' in new.read('correctness/source/src/fow_bounded.py')
        rows = [json.loads(s) for s in (out/arm/'wire.jsonl').read_text().splitlines()]
        assert len(rows) == 1 and rows[0]['error'] is None and rows[0]['kingGuard']['completed']
        assert rows[0]['preExpansionCheckpoint']['enabled']
    assert len(decisions) == 40
    return dict(passed=True,decisions=decisions,packages=result['packages'],pins=pins,
        faultPairs=4,defaultOffParity=True,fixedWorkSearchUnchanged=True,strengthEvidence=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(); parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True); args = parser.parse_args()
    with compute_slot('independent completed-pass publication review'):
        result = review(args.plan.resolve()); save(args.output,result)
        print(json.dumps(dict(passed=True,decisions=len(result['decisions']),faultPairs=result['faultPairs'])))
