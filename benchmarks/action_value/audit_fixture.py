"""Exercise the complete compressed audit on consumed pilot evidence only."""
import argparse
import json
from pathlib import Path
import shutil
import sys

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.action_value.audit_case import audit
from benchmarks.action_value.audit_evidence import read,configure,sha
from benchmarks.action_value.audit import save
from benchmarks.action_value.storage import compact

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--output',type=Path,required=True);a=ap.parse_args()
    a.output=a.output.resolve();a.output.mkdir(exist_ok=False);fixture=a.output/'fixture';fixture.mkdir()
    plan=read(ROOT/'benchmarks/plans/sketch5-stateful-actions-2026-11-12-v1.json')
    old=ROOT/plan['output'];plan['output']=str(fixture.relative_to(ROOT));plan['repeats']=4
    configure(plan)
    from benchmarks.action_value.features import extract
    labels=['parent-00']+[f'rollout-00-{j}-{k}' for j in range(4) for k in (0,1)]
    for name in labels:
        folder=fixture/name;shutil.copytree(old/name,folder)
        if name=='parent-00':save(folder/'features.json',extract(read(folder/'parent.json')))
        summary=compact(folder);attempt=read(folder/'attempt.json');attempt['compression']=summary
        (folder/'attempt.json').write_text(json.dumps(attempt))
    for name in ('hardware.json','selection.json'):shutil.copyfile(old/name,fixture/name)
    collection=read(old/'collection.json');collection['results']=[r for r in collection['results'] if r['label'] in labels]
    save(fixture/'collection.json',collection)
    baseline=audit(plan,0);assert baseline['passed'] and len(baseline['continuations'])==8
    save(a.output/'baseline.json',baseline)
    # Mutate a declared result while keeping parseability; the independent
    # referee/collection comparison must reject it.
    collection['results'][0]['result']='0-1' if collection['results'][0]['result']!='0-1' else '1-0'
    (fixture/'collection.json').write_text(json.dumps(collection))
    try:audit(plan,0)
    except AssertionError:rejected=True
    else:raise AssertionError('Changed continuation outcome accepted')
    result=dict(passed=True,consumedDevelopmentOnly=True,continuationsAudited=8,
        privateCheckpointsAudited=2,qualifiedDecisions=baseline['qualified'],
        corruptedOutcomeRejected=rejected,noBotOrTrainingProcesses=True,
        sourceHashes={str(p.relative_to(ROOT)):sha(p) for p in (ROOT/'benchmarks/action_value').glob('audit*.py')})
    save(a.output/'result.json',result);print(json.dumps(result,indent=2))

if __name__=='__main__':main()
