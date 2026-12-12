"""Read-only review of completed V3 checks after its log-glob reporting error.

No candidate is rerun. Keep the original failed job and all evidence intact.
"""
from pathlib import Path
import hashlib
import json
import statistics
import sys
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.startup_admission import audit

def read(path): return json.loads(path.read_text())
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()

def main():
    source=ROOT/'results/sketch5-memory-growth-qualify-2026-11-18-v3'
    plan=read(source/'protocol.json')
    pins={**plan['hashes'],**plan['remoteHashes']}
    for n,h in pins.items(): assert sha(ROOT/n)==h,n
    assert read(source/'failure.json')['error']=="KeyError('pid')"
    archive=source/'fogitos-memory-growth-128-rc1.zip'
    assert sha(archive)==plan['priorCandidateSha256']
    parent=ROOT/plan['parentArchive']
    with ZipFile(archive) as z, ZipFile(parent) as old:
        manifest=read(source/'package/package-manifest.json')
        assert json.loads(z.read('package-manifest.json'))==manifest
        assert manifest['memoryGrowth'] and manifest['baseArchiveSha256']==sha(parent)
        for n,item in manifest['files'].items():
            blob=z.read(n)
            assert hashlib.sha256(blob).hexdigest()==item['sha256']
            assert sha(source/'package'/n)==item['sha256']
        changed={n for n in old.namelist() if old.read(n)!=z.read(n)}
        assert changed=={'correctness/source/src/fow_bounded.py','benchmarks/misty_catastrophe_shortcircuit/policy.py',
                         'benchmarks/misty_deadline_contract/adapter.py','launch.py','package-manifest.json'}
    modes=('original','off','on','timed','rss','virtual','unreadable','deadline','critical')
    records=[];natural=[]
    for i,case_path in enumerate(plan['cases']):
        case=read(ROOT/case_path);rows={}
        for mode in modes:
            evidence=read(source/f'case-{i:02d}-{mode}.json');assert evidence['passed'] and evidence['mode']==mode
            row=evidence['turn'];rows[mode]=row
            assert row['ply']==row['endpoint']==case['ply']==row['snapshot']['endpoint']
            assert row['snapshot']['digest']==row['digest']==row['anytimeSearch']['checkedDigest']
            assert row['move']==row['kingGuard']['output']==row['anytimeSearch']['checkedMove']
            assert row['error'] is None and row['iterations']>0 and row['kingGuard']['completed']
            assert row['decisionSeconds']<=row['budgetSeconds']+.05
            assert row['uci']['restarts']==row['uci']['hardKills']==0
            assert len(row['roots'])<=128
            if mode in ('rss','virtual','unreadable'):
                m=row['memoryGrowth'];expected={'rss':'rss_headroom','virtual':'virtual_headroom','unreadable':'measurement_unavailable'}[mode]
                assert m['growthFrozen'] and m['freezeReason']==expected and row['iterations']==64
                assert set(evidence['frozenNodeSamples'])=={row['treeNodes']} and evidence['injected']>0
            if mode=='critical': assert row['memoryGrowth']['stopReason']=='memory_publication' and evidence['injected']>0
            if mode=='deadline': assert row['searchInterrupted'] and evidence['injected']==1
            if mode in ('on','timed'):natural.append(row)
        for mode in ('off','on'):
            for key in ('move','iterations','treeNodes','roots','currentWorlds','endpoint','digest'):
                assert rows['original'][key]==rows[mode][key],(i,mode,key)
            assert rows['original']['kingGuard']['values']==rows[mode]['kingGuard']['values']
        assert rows['off']['memoryGrowth']['samples']==0
        records.append(dict(case=case_path,parity=True,pressure=True,deadline=True,critical=True))
    # The original glob included wire.startup.jsonl, a different stage schema.
    startup=audit(sorted(source.glob('case-*.startup.jsonl')),1)
    assert startup['initializations']==36 and startup['maximumConcurrentStartup']==1
    assert all(x['error'] is None for x in startup['intervals'])
    wire_rows=[json.loads(l) for l in (source/'wire.jsonl').read_text().splitlines()]
    wire,=wire_rows
    stages=[json.loads(l) for l in (source/'wire.startup.jsonl').read_text().splitlines()]
    assert stages[-1]['stage']=='ready' and stages[-1]['seconds']<15
    assert wire['ply']==0 and wire['error'] is None and wire['kingGuard']['completed']
    assert wire['move']==wire['anytimeSearch']['checkedMove']
    assert wire['decisionSeconds']<=wire['budgetSeconds']+.05
    assert wire['uci']['restarts']==wire['uci']['hardKills']==0
    assert read(source/'wire.launch.json')['candidate']==manifest['candidate']
    natural.append(wire)
    for row in natural:
        m=row['memoryGrowth']
        assert m['enabled'] and not m['measurementFailed'] and m['nodeCeiling'] is None
        assert m['sampledPeakRssBytes']<m['rssLimitBytes'] and m['sampledPeakVirtualBytes']<m['virtualLimitBytes']
    seals={str(p.relative_to(ROOT)):sha(p) for p in sorted(source.glob('*')) if p.is_file()}
    pins[str(Path(__file__).relative_to(ROOT))]=sha(Path(__file__))
    result=dict(passed=True,source=str(source.relative_to(ROOT)),originalJobFailed=True,
        reportingRepair='Audit only case-*.startup.jsonl as slot logs; wire startup has its own stage schema.',
        rerunDecisions=0,decisions=36,wireDecisions=1,strengthEvidence=False,
        package=dict(archive=str(archive.relative_to(ROOT)),sha256=sha(archive),label=manifest['candidate']),
        comparisons=records,startup=startup,pins=pins,seals=seals,
        naturalMemory=dict(maxSampledRssMiB=max(r['memoryGrowth']['sampledPeakRssBytes'] for r in natural)/1024**2,
            medianSamplingMilliseconds=statistics.median(r['memoryGrowth']['sampleSeconds']*1000 for r in natural)),
        wire=dict(move=wire['move'],seconds=wire['decisionSeconds'],iterations=wire['iterations'],nodes=wire['treeNodes']))
    output=ROOT/'results/local-memory-growth-qualification-review-2026-11-18-v1.json'
    with output.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps({k:result[k] for k in ('passed','decisions','rerunDecisions','naturalMemory','wire')}))

if __name__=='__main__':
    with compute_slot('read-only memory-growth qualification review'):main()
