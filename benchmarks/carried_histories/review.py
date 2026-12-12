"""Post-seal replay of trajectories through the independent Python referee."""
import copy
from pathlib import Path
from benchmarks.submission_composition.study import read,sha
from benchmarks.carried_histories.study import check_cloud,read_gz
from benchmarks.carried_histories.reference import check,apply_record,compare
from benchmarks.persistent_bridge.reference import check_partition,verify

ROOT=Path(__file__).resolve().parents[2]


def review(path):
    plan=read(path);out=ROOT/plan['output'];assert read(out/'protocol.json')==plan
    pins={**plan['hashes'],**plan.get('remoteHashes',{})}
    for name,h in pins.items():assert sha(ROOT/name)==h,name
    seal=read(out/'sealed.json')
    for name,h in seal.items():assert sha(out/name)==h,name
    assert sha(out/'carried.so')==read(out/'build.json')['binarySha256']
    lanes=read(out/'hardware.json')['lanes'];assert len(set(sum(lanes,[])))==len(sum(lanes,[]))
    cases=read(out/'cases.json');odds=read(ROOT/plan['odds']);head=read(ROOT/plan['head'])['weights']
    comparisons=streams=records=boundaries=trials=parity=0;max_seconds=max_rss=0.;negative=None
    for i,case in enumerate(cases):
        for model in (0,1):
            result=read(out/f'result-{i:02}-m{model}.json');assert result['contracts']['passed']
            assert result['affinity'] in [sorted(x) for x in lanes]
            assert result['peakRssKiB']<plan['resources']['rssGateGiB']*1024**2
            cloud=read_gz(out/f'cloud-{i:02}-m{model}.json.gz')
            summary=check_cloud(cloud,case,model,odds,head,plan);assert summary==result['cloud']
            comparisons+=1;records+=summary['records'];trials+=summary['trials'];parity+=result['parityTrials']
            boundaries+=result['boundaries'];max_seconds=max(max_seconds,result['elapsed']);max_rss=max(max_rss,result['peakRssKiB'])
            for row in cloud['records']:
                if negative is None and row['globalLogWeight'] is not None and row['factors']:
                    negative=(row,case,model)
            for stream in read_gz(out/f'streams-{i:02}-m{model}.json.gz'):
                table={};cache={};source=stream['source'];prefix=dict(case,events=case['events'][:source['endpoint']])
                check_partition(source,prefix,model,odds,head)
                for j,row in enumerate(stream['inputs']):
                    verify(row,source,prefix,model,odds,head,cache={})
                    if row['globalLogWeight'] is not None:
                        table[j]={k:row[k] for k in ('fen','repetitions','depth','globalLogWeight')};table[j]['id']=j
                for row in stream['records']:check(row,case,model,odds,head,cache);apply_record(table,row)
                compare(table,stream['particles']);assert not stream['state']['pending']
                assert stream['state']['trials']==len(stream['inputs'])
                streams+=1;records+=len(stream['records']);boundaries+=stream['slicedBoundaries']
            print('audited cloud',i,model,flush=True)
    assert negative is not None
    row,case,model=negative;bad=[]
    x=copy.deepcopy(row);x['globalLogWeight']+=.1;bad.append(x)
    x=copy.deepcopy(row);x['depth']+=1;bad.append(x)
    x=copy.deepcopy(row);x['factors'][0]+=.1;bad.append(x)
    for x in bad:
        try:check(x,case,model,odds,head)
        except AssertionError:pass
        else:raise AssertionError('independent checker accepted corrupt trajectory')
    assert comparisons==len(cases)*2
    assert streams==sum(bool(c.get('generated')) for c in cases)*2*2*plan['interleaveSeeds']
    return dict(passed=True,comparisons=comparisons,streams=streams,independentCarryRecords=records,
                interruptionBoundaries=boundaries,importanceTrials=trials,defaultApiParityTrials=parity,
                corruptionsRejected=len(bad),sourcePins=len(pins),sealedFiles=len(seal),
                maximumCaseSeconds=max_seconds,maximumRssKiB=max_rss,playingStrength=False,
                interpretation='Mechanics of an empirical importance cloud with unequal fresh cohorts and zero-weight trials retained in its global denominator. Independent Python paths and exact small-case expectation checks; no resampling, actual-history accuracy, whole-game strength or default integration. Wall-clock collection is not claimed unbiased under outcome-dependent stopping.')
