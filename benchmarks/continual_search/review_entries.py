"""Read-only artifact audit; does not build or execute playing code."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import tarfile


def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True);ap.add_argument('--output',type=Path,required=True)
    a=ap.parse_args();p=read(a.plan);out=Path(p['output']);g=read(out/'gate.json')
    assert read(out/'protocol.json')==p and g['completed'] and g['passed']
    assert read(out/'inputs-before.json')==read(out/'inputs-after.json')==p['hashes']
    assert {name:sha(name) for name in p['hashes']}==p['hashes']
    manifest=read(out/'build-manifest.json');assert manifest['protocolSha256']==sha(a.plan)
    pins=manifest['hashes']
    # Independently derive both native source texts from the pinned archive.
    with tarfile.open(p['sourceArchive']) as archive:
        source={m.name:archive.extractfile(m).read() for m in archive.getmembers() if m.isfile()}
    assert {n:hashlib.sha256(v).hexdigest() for n,v in source.items()}==p['sourceHashes']
    anchor='    // --- solution / snapshot accessors (read-side, for parity + extraction) ---'
    for arm in ('parent','candidate'):
        for name,raw in source.items():
            if name=='fow_rust/src/lib.rs' and arm=='candidate':
                text=raw.decode().replace('struct EqNode {','#[derive(Clone)]\nstruct EqNode {')
                text=text.replace(anchor,Path(p['nativePatch']).read_text()+'\n'+anchor)
                raw=text.replace(anchor,Path(p['resolvePatch']).read_text()+'\n'+Path(p['entryPatch']).read_text()+'\n'+anchor).encode()
            assert pins[str(Path(p['build'])/arm/'source'/name)]==hashlib.sha256(raw).hexdigest()
    candidate_hashes={h for path,h in pins.items() if '/candidate/native/' in path and path.endswith('.so')}
    parent_hashes={h for path,h in pins.items() if '/parent/native/' in path and path.endswith('.so')}
    assert len(candidate_hashes)==len(parent_hashes)==1 and candidate_hashes!=parent_hashes
    labels=['parent-parity','candidate-parity','contracts']+[f'case-{i}' for i in range(8)]
    for label in labels:
        execution=read(out/label/'execution.json');assert execution['returncode']==0
        assert execution['elapsedSeconds']<=p['childSeconds']+2
        assert execution['peakProcessTreeRssBytes']<p['resources']['rssGateGiB']*1024**3
        identity=read(out/label/'native-identity.json')
        expected=parent_hashes if label=='parent-parity' else candidate_hashes
        assert identity['sha256'] in expected
        assert not (out/label/'failure.json').exists()
    assert read(out/'parent-parity/result.json')==read(out/'candidate-parity/result.json')
    contract=read(out/'contracts/result.json');assert contract==g['contracts']
    assert contract['entries']['passed'] and contract['native']['passed']
    assert len(contract['entries']['cases'])==6 and len(contract['native']['cases'])==2
    assert all(row['cutInvariant'] and row['gadgetReplacementNotMultiplication'] for row in contract['entries']['cases'])
    assert all(row['transactionalRejections']==6 and row['identicalBoardsNotMerged'] and row['ownInformationShared'] and row['opponentInformationSeparated'] and row['expansionAndForkPreserved'] for row in contract['native']['cases'])
    summaries=[]
    for i in range(8):
        r=read(out/f'case-{i}/result.json');b=read(out/f'case-{i}/boundary.json');k=read(p['cases'][i]['knowledge'])
        assert r==g['cases'][i] and r['passed'] and r['index']==i
        flattened=[n for row in b['groups'] for n in row['roots']]
        assert len(set(flattened))==len(flattened) and set(flattened)==set(k['retained'])
        supported=set();mass=0.
        for row in b['groups']:
            assert row['supported']==(row['counterfactualMass']>0)
            mass+=row['counterfactualMass']
            if row['supported']:
                assert len(row['conditionalChance'])==len(row['roots'])
                assert math.isclose(math.fsum(row['conditionalChance']),1.,abs_tol=1e-12)
                assert all(q>=0 for q in row['conditionalChance']) and math.isfinite(row['opponentExitValue'])
                supported.update(row['roots'])
            else:
                assert row['opponentExitValue'] is None and row['conditionalChance'] is None
        assert len(flattened)-len(supported)==r['unsupportedRoots']
        assert len(set(k['current'])&supported)==r['supportedCurrentRoots']
        summaries.append(r)
    hw=read(out/'hardware.json');lanes=hw['lanes']
    assert len(lanes)==8 and len({c for lane in lanes for c in lane})==32
    progress=read(out/'progress.json');assert progress['status']=='completed' and progress['passed']
    assert len(progress['attempts'])==8 and all(r['ok'] for r in progress['attempts'])
    status=read('results/remote-status.json');job=next(j for j in status['jobs'] if j['id']==p['id'])
    assert job['status']=='completed' and job['exitCode']==0 and not job['processPresent']
    result=dict(passed=True,checkedAt=datetime.now(timezone.utc).isoformat(),job=job,
                sourcePins=len(p['hashes']),nativeSourcesIndependentlyDerived=True,
                loadedBinaryHashesVerified=True,defaultOffParity=True,repeatedCutCases=6,nativeColorCases=2,transactionalRejections=12,cases=summaries,
                totalRetainedRoots=sum(len(read(out/f'case-{i}/boundary.json')['whiteValues']) for i in range(8)),
                totalUnsupportedRoots=sum(r['unsupportedRoots'] for r in summaries),
                chanceAssumption='Explicit asymmetric synthetic current-game entry products; no historical posterior claim.',
                strengthEvidence=False,playingControllerQualified=False,rootChanceInOldPlayingGameNotReconstructed=True)
    with a.output.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ['cases','job']}))


if __name__=='__main__':main()
