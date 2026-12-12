"""Independent read-only evidence audit; never reruns a bot decision."""
import copy
import hashlib
import json
from pathlib import Path
import statistics
import sys
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.misty_v1_opponents.decision_contract import audit_decision
from benchmarks.submission_composition.study import read,save,sha


def main():
    plan=read(ROOT/'benchmarks/plans/sketch5-quick-standby-2026-11-17-v2.json')
    out=ROOT/plan['output']; review=read(out/'review.json')
    assert review['passed'] and review['decisions']==48
    pins={**plan['hashes'],**plan['remoteHashes']}
    checked=0
    for path,digest in pins.items():
        file=ROOT/path
        if file.exists(): assert sha(file)==digest,path; checked+=1
    summaries={}; verified=0
    for arm in ('old-fixed','old-growth','quick-fixed','quick-growth'):
        rows=[]
        for i,case_path in enumerate(plan['cases']):
            f=out/f'case-{i:02d}-{arm}.json';result=read(f);case=read(ROOT/case_path)
            assert result['caseSha256']==sha(ROOT/case_path)
            row=result['turn']; rows.append(row)
            assert row['move'] in result['legal'] and row['ply']==case['ply']
            assert row['endpoint']==case['ply'] and row['digest']==result['digest']
            assert row['decisionSeconds']<=row['budgetSeconds']+.05
            if arm.startswith('quick'):
                normalized=copy.deepcopy(row)
                if row['error']:
                    assert row['error']=='whole-turn commit deadline' and row['source']=='search_checkpoint'
                    assert row['commits'][-1][1]==row['move']
                    normalized['error']=None
                audit_decision(normalized,case['observations'][-1],case['side'])
                if row['source'] not in ('emergency','book'):
                    assert result['checkpoint']['fullyCheckedMove']==row['move']
                    assert result['checkpoint']['fullyCheckedIterations']>0
            if i<plan['resumedCases']:
                assert sha(f)==sha(ROOT/plan['resumeOutput']/f.name)
            verified+=1
        summaries[arm]=dict(decisions=len(rows),medianIterations=statistics.median(r['iterations'] for r in rows),
            medianSeconds=statistics.median(r['decisionSeconds'] for r in rows),
            incompleteKingChecks=sum(r['source'] not in ('emergency','book') and not (r['kingGuard'] or {}).get('completed') for r in rows))
    for mode in ('guard','expansion','hard','late_commit'):
        fault=read(out/(mode+'.json'));assert fault['passed']
        row=fault['result']['turn']; assert row['kingGuard']['output']==row['move']
        if mode!='expansion': assert row['commits'][-1][1]==row['move']
    with ZipFile(ROOT/plan['parentArchive']) as parent:
        for arm, receipt in review['packages'].items():
            archive=ROOT/receipt['archive'];assert sha(archive)==receipt['sha256']
            with ZipFile(archive) as z:
                manifest=json.loads(z.read('package-manifest.json'))
                assert manifest['candidate']==receipt['label']
                for name,item in manifest['files'].items():
                    blob=z.read(name);assert hashlib.sha256(blob).hexdigest()==item['sha256'] and len(blob)==item['bytes'],name
                for name in parent.namelist():
                    if name.endswith('.so') or name.endswith('/stockfish'):
                        assert z.read(name)==parent.read(name),name
    return dict(passed=True,localInputPins=checked,decisions=verified,resumedDecisions=8,
        arms=summaries,faults=4,packageHashes={k:v['sha256'] for k,v in review['packages'].items()},
        nativeAndEvaluatorUnchanged=True,strengthEvidence=False)


if __name__=='__main__':
    with compute_slot('quick standby closed evidence audit'):
        result=main()
        save(ROOT/'results/local-quick-standby-review-2026-11-17-v1.json',result)
        print(json.dumps(result,indent=2))
