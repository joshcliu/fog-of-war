"""Read-only completion/provenance/clock audit of short controller episodes."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
import math
import statistics
import tarfile
from pathlib import Path


def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',required=True,type=Path);ap.add_argument('--output',required=True,type=Path)
    a=ap.parse_args();p=read(a.plan);out=Path(p['output']);g=read(out/'gate.json')
    assert g['completed'] and g['integrityPassed']
    assert read(out/'protocol.json')==p
    assert read(out/'inputs-before.json')==read(out/'inputs-after.json')==p['hashes']
    assert {name:sha(name) for name in p['hashes']}==p['hashes']
    original=read(p['baseManifest']);manifest=read(out/'build-manifest.json')
    assert manifest['protocolSha256']==sha(a.plan)
    assert manifest['baseManifestSha256']==sha(p['baseManifest'])
    pins=manifest['hashes']
    # Derive the base source independently from the original archive + qualified
    # patches, then the new candidate from exactly one additional native patch.
    with tarfile.open(p['sourceArchive']) as archive:
        source={m.name:archive.extractfile(m).read() for m in archive.getmembers() if m.isfile()}
    assert {n:hashlib.sha256(v).hexdigest() for n,v in source.items()}==p['sourceHashes']
    anchor='    // --- solution / snapshot accessors (read-side, for parity + extraction) ---'
    for name,raw in source.items():
        if name=='fow_rust/src/lib.rs':
            text=raw.decode().replace('struct EqNode {','#[derive(Clone)]\nstruct EqNode {')
            text=text.replace(anchor,Path('benchmarks/continual_search/fork_v7.rs.inc').read_text()+'\n'+anchor)
            raw=text.replace(anchor,Path('benchmarks/continual_search/resolve.rs.inc').read_text()+'\n'+Path('benchmarks/continual_search/informed_root.rs.inc').read_text()+'\n'+anchor).encode()
        basehash=hashlib.sha256(raw).hexdigest()
        assert original['hashes'][str(Path(p['baseBuild'])/'candidate/source'/name)]==basehash
        assert pins[str(Path(p['build'])/'parent/source'/name)]==basehash
        if name=='fow_rust/src/lib.rs':raw=raw.decode().replace(anchor,Path(p['boundaryPatch']).read_text()+'\n'+anchor).encode()
        assert pins[str(Path(p['build'])/'candidate/source'/name)]==hashlib.sha256(raw).hexdigest()
    oldnative={v for k,v in original['hashes'].items() if '/candidate/native/' in k and k.endswith('.so')}
    parentnative={v for k,v in pins.items() if '/parent/native/' in k and k.endswith('.so')}
    candidatenative={v for k,v in pins.items() if '/candidate/native/' in k and k.endswith('.so')}
    assert oldnative==parentnative and len(parentnative)==len(candidatenative)==1 and parentnative!=candidatenative
    build=read(out/'build-candidate/execution.json');assert build['returncode']==0
    assert read(out/'parent-parity/result.json')==read(out/'candidate-parity/result.json')
    checks=read(out/'contracts/result.json');assert checks['passed']
    oracle=read(out/'mixed-oracle/result.json')
    assert oracle['passed'] and oracle['passes']==576 and len(oracle['cases'])==48
    assert oracle['maxError']<=2e-10 and oracle['rejectedInputs']==6
    assert g['mixedOraclePassed']
    labels=['parent-parity','candidate-parity','contracts','mixed-oracle','boundary-contracts']+[f'case-{i}' for i in range(len(p['cases']))]
    for label in labels:
        execution=read(out/label/'execution.json');assert execution['returncode']==0
        assert execution['elapsedSeconds']<=p['childSeconds']+2
        assert execution['peakProcessTreeRssBytes']<p['resources']['rssGateGiB']*1024**3
        arm='parent' if label=='parent-parity' else 'candidate'
        hashes={v for k,v in manifest['hashes'].items() if f'/{arm}/native/' in k and k.endswith('.so')}
        assert len(hashes)==1 and read(out/label/'native-identity.json')['sha256'] in hashes
        assert not (out/label/'failure.json').exists()
    summaries=[]
    for i,case in enumerate(p['cases']):
        result=read(out/f'case-{i}/result.json');assert result==g['episodes'][i] and result['passed']
        rows=[json.loads(line) for line in (out/f'case-{i}/decisions.jsonl').read_text().splitlines()]
        assert len(rows)==result['decisions']
        clock=180.;sources={};reused=useful=0
        for j,row in enumerate(rows):
            allowance=min(max(0.,clock-min(.25,.1*clock)),min(5.,1.6+max(0.,clock-10.)/50.))
            assert math.isclose(row['budgetSeconds'],allowance,abs_tol=1e-10)
            assert row['seconds']<=allowance+p['maxOvershootSeconds'] and clock>row['seconds']
            clock+=2.-row['seconds']
            assert row['oldBlueprintUnchanged'] and row['currentRootsMatchPrivateView'] and row['privateHistoryOnly']
            assert not row['usesOldCommitGuards'] and row['currentWorlds']>0
            assert row['uci']['hardKills']==row['uci']['restarts']==0 and row['source']!='emergency'
            assert row['ply']==2*j+(0 if case['side'] else 1)
            assert len(row['privateInputs'])==(1 if j==0 and case['side'] else 2)
            search=row['search'];policy=search['policy']
            assert search['nativeBoundary']==case['nativeBoundary']
            assert search['mixedResolveMaxmargin'] and not search['basicResolveOnly']
            assert 0<search['minGlobalEntryMass']<=1.
            assert 0<=search['pureMaxmarginPasses']<=search['maxmarginActivePasses']<=search['iterations']
            assert search['nodes']<=p['configuration']['nodeCap'] and math.isclose(sum(policy.values()),1.,abs_tol=1e-10)
            assert row['move']==min(policy,key=lambda m:(-policy[m],m))
            carried=search['coldReason'] is None
            reused+=carried;useful+=carried and search['carriedExpanded']>0
            assert carried==(row['source']=='continual-search')
            if not case['continual']:assert search['carriedNodes']==0 and not carried
            sources[row['source']]=sources.get(row['source'],0)+1
        assert result['pureMaxmarginPasses']==sum(r['search']['pureMaxmarginPasses'] for r in rows)
        assert result['maxmarginActivePasses']==sum(r['search']['maxmarginActivePasses'] for r in rows)
        assert result['minGlobalEntryMass']==min(r['search']['minGlobalEntryMass'] for r in rows)
        assert result['zeroEntranceReadouts']==sum(r['search']['zeroEntranceReadouts'] for r in rows)
        assert reused==result['reusedDecisions'] and useful==result['usefullyReusedDecisions']
        boundaries=[json.loads(line) for line in (out/f'case-{i}/boundary-audit.jsonl').read_text().splitlines()]
        assert all(b['passed'] and b['unchanged'] and b['maxError']<=2e-10 for b in boundaries)
        assert all(len(b['seconds'][k])==p['timingRepeats'] and b[k+'Median']==statistics.median(b['seconds'][k]) for b in boundaries for k in ('native','reference'))
        summaries.append(dict(**result,sources=sources,finalClockSeconds=clock,
            averageDecisionSeconds=sum(r['seconds'] for r in rows)/len(rows),
            maxTransferSeconds=max(r['search']['transferSeconds'] for r in rows),
            maxConditionSeconds=max(r['search']['conditionSeconds'] for r in rows),
            maxBoundarySeconds=max(r['search']['boundarySeconds'] for r in rows),
            boundaryAudits=len(boundaries),
            boundaryReferenceSeconds=sum(b['referenceMedian'] for b in boundaries),
            boundaryNativeSeconds=sum(b['nativeMedian'] for b in boundaries),
            retainedExpanded=sum(r['search']['carriedExpanded'] for r in rows)))
    expected=all(r['decisions']>=p['minimumDecisions'] and (not r['continual'] or r['usefullyReusedDecisions']>=1) for r in summaries)
    audits=sum(s['boundaryAudits'] for s in summaries)
    speedup=sum(s['boundaryReferenceSeconds'] for s in summaries)/sum(s['boundaryNativeSeconds'] for s in summaries)
    assert audits==g['boundaryAudits'] and math.isclose(speedup,g['boundarySpeedup'],rel_tol=1e-12)
    bc=read(out/'boundary-contracts/result.json')
    assert bc['passed'] and bc['transactionalRejections']==14 and len(bc['comparisons'])==6
    expected=expected and audits>=p['minimumBoundaryAudits'] and speedup>=p['minimumBoundarySpeedup']
    assert g['passed']==expected
    status=read('results/remote-status.json');job=next(j for j in status['jobs'] if j['id']==p['id'])
    assert job['status']=='completed' and job['exitCode']==0 and not job['processPresent']
    hw=read(out/'hardware.json');assert len(hw['lanes'])==4 and len({c for l in hw['lanes'] for c in l})==16
    review=dict(passed=True,studyGatePassed=expected,checkedAt=datetime.now(timezone.utc).isoformat(),job=job,
        oraclePasses=oracle['passes'],oracleMaxError=oracle['maxError'],sourcePins=len(p['hashes']),defaultOffParity=True,nativeSourceIndependentlyDerived=True,parentNativeUnchanged=True,episodes=summaries,boundaryAudits=audits,boundarySpeedup=speedup,
        strengthEvidence=False,automaticStrengthGames=False)
    with a.output.open('x') as f:json.dump(review,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in review.items() if k!='job'}))


if __name__=='__main__':main()
