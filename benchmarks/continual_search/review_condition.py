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
    a=ap.parse_args();p=read(a.plan);out=Path(p['output'])
    gate=read(out/'gate.json') if (out/'gate.json').exists() else None
    assert read(out/'protocol.json')==p
    terminal=read(out/'terminal-hashes.json')
    assert terminal['passed']
    assert read(out/'inputs-before.json')==terminal['inputs']==p['hashes']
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
        if name=='fow_rust/src/lib.rs':
            raw=raw.decode().replace(anchor,Path('benchmarks/continual_search/boundary_native.rs.inc').read_text()+'\n'+anchor).encode()
        basehash=hashlib.sha256(raw).hexdigest()
        assert original['hashes'][str(Path(p['baseBuild'])/'candidate/source'/name)]==basehash
        assert pins[str(Path(p['build'])/'parent/source'/name)]==basehash
        if name=='fow_rust/src/lib.rs':raw=raw.decode().replace(anchor,Path(p['conditionPatch']).read_text()+'\n'+anchor).encode()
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
    assert terminal['build']==manifest['hashes']
    labels=['parent-parity','candidate-parity','contracts','mixed-oracle','condition-contracts']
    for label in labels:
        execution=read(out/label/'execution.json');assert execution['returncode']==0
        assert execution['elapsedSeconds']<=p['childSeconds']+2
        assert execution['peakProcessTreeRssBytes']<p['resources']['rssGateGiB']*1024**3
        arm='parent' if label=='parent-parity' else 'candidate'
        hashes={v for k,v in manifest['hashes'].items() if f'/{arm}/native/' in k and k.endswith('.so')}
        assert len(hashes)==1 and read(out/label/'native-identity.json')['sha256'] in hashes
        assert not (out/label/'failure.json').exists()
    summaries=[];all_boundaries=[];failures=[];completed=0
    for i,case in enumerate(p['cases']):
        folder=out/f'case-{i}';ex=read(folder/'execution.json');startup=read(folder/'startup.json')
        ident=read(folder/'native-identity.json');assert ident['sha256'] in candidatenative
        rows=[json.loads(line) for line in (folder/'decisions.jsonl').read_text().splitlines()]
        attempts=[json.loads(line) for line in (folder/'attempted-decisions.jsonl').read_text().splitlines()]
        assert len(attempts)>=len(rows)
        for row,attempt in zip(rows,attempts):
            assert all(row[k]==v for k,v in attempt.items())
        boundaries=[json.loads(line) for line in (folder/'condition-audit.jsonl').read_text().splitlines()]
        all_boundaries.extend(boundaries);completed+=len(rows)
        failed=(folder/'failure.json').exists()
        if failed:
            failures.append(dict(index=i,error=read(folder/'failure.json'),completedDecisions=len(rows),lastAttempt=attempts[-1] if attempts else None))
            assert ex['returncode']!=0
        else:
            result=read(folder/'result.json');assert result['passed'] and ex['returncode']==0
            assert result['decisions']==len(rows)
        clock=180.
        for j,row in enumerate(rows):
            allowance=min(max(0.,clock-min(.25,.1*clock)),min(5.,1.6+max(0.,clock-10.)/50.))
            assert math.isclose(row['budgetSeconds'],allowance,abs_tol=1e-10)
            assert row['seconds']<=allowance+p['maxOvershootSeconds'] and clock>row['seconds']
            clock+=2.-row['seconds']
            search=row['search'];policy=search['policy']
            assert row['privateHistoryOnly'] and row['oldBlueprintUnchanged'] and row['currentRootsMatchPrivateView']
            assert row['source']!='emergency' and row['uci']['restarts']==row['uci']['hardKills']==0
            assert search['nativeBoundary']==case['nativeBoundary'] and search['nodes']<=p['configuration']['nodeCap']
            assert search['minGlobalEntryMass']>0 and search['mixedResolveMaxmargin']
            assert row['move']==min(policy,key=lambda m:(-policy[m],m))
            assert math.isclose(sum(policy.values()),1.,abs_tol=1e-10)
        for b in boundaries:
            assert b['passed'] and b['unchanged'] and b['privateObservationsOnly'] and not b['positionDeduplication']
            assert b['current']==sorted(set(b['current']))
            for mode in ('native','reference'):
                assert len(b['seconds'][mode])==p['timingRepeats']
                assert b[mode+'Median']==statistics.median(b['seconds'][mode])
        summaries.append(dict(index=i,nativeBoundary=case['nativeBoundary'],side=case['side'],failed=failed,
            completedDecisions=len(rows),startupSeconds=startup['seconds'],normal13SecondStartup=startup['normal13SecondLimitMet'],
            maxPhases={k:max((r['search'][k] for r in rows),default=0.) for k in ('transferSeconds','conditionSeconds','boundarySeconds','forkSeconds')},
            reusedDecisions=sum(r['search']['coldReason'] is None for r in rows),
            expandedReuseDecisions=sum(r['search']['carriedExpanded']>0 for r in rows),
            capacityRestarts=sum(r['search']['coldReason']=='retained-current-policy-exceeds-capacity' for r in rows),
            audits=len(boundaries),maxNodes=max((r['search']['nodes'] for r in rows),default=0)))
    bc=read(out/'condition-contracts/result.json')
    assert bc['passed'] and bc['transactionalRejections']==70 and len(bc['comparisons'])==30
    assert all(x['passed'] and x['unchanged'] for x in bc['comparisons'])
    assert len([x for x in bc['comparisons'] if x.get('emptySupport')])==10
    job=next(j for j in read('results/remote-status.json')['jobs'] if j['id']==p['id'])
    assert job['status'] in ['failed','completed'] and not job['processPresent']
    useful=not failures and all(e['completedDecisions']>=p['minimumDecisions'] and e['expandedReuseDecisions']>=1 for e in summaries)
    speedup=sum(b['referenceMedian'] for b in all_boundaries)/sum(b['nativeMedian'] for b in all_boundaries) if all_boundaries else 0.
    qualified=useful and len(all_boundaries)>=p['minimumConditionAudits'] and speedup>=p['minimumConditionSpeedup']
    if gate:
        assert job['status']=='completed' and gate['passed']==qualified
        assert gate['conditionAudits']==len(all_boundaries) and math.isclose(gate['conditionSpeedup'],speedup)
    else:assert job['status']=='failed' and not qualified
    result=dict(passed=True,artifactAuditPassed=True,studyGatePassed=qualified,checkedAt=datetime.now(timezone.utc).isoformat(),
        job=job,sourcePins=len(p['hashes']),terminalHashesVerified=True,nativeSourceIndependentlyDerived=True,
        defaultOffParity=True,oraclePasses=oracle['passes'],privateRuleFixtures=10,transactionalRejections=70,
        completedLoggedDecisions=completed,failures=failures,episodes=summaries,privateTransitionAudits=len(all_boundaries),
        aggregateConditionSpeedup=speedup,
        strengthEvidence=False,mechanicsQualified=qualified,normalStartupQualified=all(e['normal13SecondStartup'] for e in summaries),
        limitations=['Phase-only speedup; no whole-turn or strength claim.',
            'Post-decision reference checks are not charged to game clock; they never supply referee truth to the policy.',
            'Original13second startup qualification separately reported. No automatic games or default changes.'])
    with a.output.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('job','episodes')}))


if __name__=='__main__':main()
