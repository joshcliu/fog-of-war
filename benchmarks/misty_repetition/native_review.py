"""Read-only terminal audit; no engine calls, games, or rollout decisions."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.misty_reachability.local import sha,save


def read(p):return json.loads(Path(p).read_text())


def review(plan_path):
    plan=read(plan_path);out=ROOT/plan['output'];progress=read(out/'progress.json')
    assert read(out/'protocol.json')==plan
    assert progress['status']=='completed' and progress['active'] is None
    expected=['prepare','build','native-parent','native-off','seed-preservation',
              'counterfactual-oracle','draw-contracts','private-expansion']
    assert [a['id'] for a in progress['attempts']]==expected
    for a in progress['attempts']:
        assert a['status']=='completed' and a['returncode']==0 and a['error'] is None
        assert a['peakRssBytes']<=6*1024**3
    for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
    manifest=read(out/'candidate-manifest.json')
    assert manifest['protocolSha256']==sha(plan_path)
    assert not manifest['defaultEnabled'] and not manifest['playingControllerIntegrated']
    for name,digest in manifest['hashes'].items():assert sha(name)==digest,name
    parent=ROOT/plan['source'];candidate=ROOT/plan['build']/'source'
    changed=[str(f.relative_to(candidate)) for f in candidate.rglob('*')
             if f.is_file() and '__pycache__' not in f.parts
             and sha(f)!=sha(parent/f.relative_to(candidate))]
    assert sorted(changed)==['fow_rust/src/lib.rs','src/fow_chess/cfr/gt_cfr.py']
    assert read(out/'native-parent/result.json')==read(out/'native-off/result.json')
    gate=read(out/'gate.json');assert gate['passed']
    for path,h in gate['resultHashes'].items():assert sha(out/path)==h
    draws=read(out/'draw-contracts/result.json');private=read(out/'private-expansion/result.json')
    assert len(draws['invalid'])==13 and len(draws['primitive'])==len(draws['hook'])==2
    assert private['exactQueries']==87 and private['eligibleQueries']==2 and private['markedNodes']==1
    # The independently audited private-index study established this witness
    # from its replay only after sealing private predictions. Match that result.
    previous=read(ROOT/'results/local-misty-indexed-repetition-2026-11-11-v1/gate.json')
    assert previous['passed']
    assert all(not gate[k] for k in ('playingControllerIntegrated','fullTurnParityTested',
                                    'linuxValidated','strengthEvidence','defaultChanged'))
    assert gate['newGames']==0
    return dict(passed=True,checkedAt=datetime.now(timezone.utc).isoformat(),
        protocol=str(plan_path.relative_to(ROOT)),protocolSha256=sha(plan_path),
        changedParentFiles=changed,defaultOffNativeParity=True,invalidCases=13,
        exactPrivateQueries=87,repeatedKeyQueries=2,markedDrawNodes=1,
        maximumPrivateTwoPlySeconds=private['maxSeconds'],
        sourceManifestSha256=sha(out/'candidate-manifest.json'),
        failedV1Preserved=True,playingControllerIntegrated=False,linuxValidated=False,
        newGames=0,strengthEvidence=False,defaultChanged=False)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    assert not a.output.exists()
    result=review(a.plan.resolve());save(a.output,result);print(json.dumps(result))


if __name__=='__main__':main()
