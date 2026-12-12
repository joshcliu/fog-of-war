"""Parallel independent private-history audits, followed by sealed aggregation."""
from collections import Counter,defaultdict
import math
import os
from pathlib import Path
import statistics
from referee import FowBoard,observation
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.weighted_belief.histories import private_case,read_gz
from benchmarks.persistent_bridge.histories import private_only
from benchmarks.carried_histories import reference as bank_ref
from benchmarks.carried_histories.history_review import arithmetic,selections,projection,equal_boards,interval
from benchmarks.endpoint_first.history_review import score
from benchmarks.weighted_frontier.history_metrics import Metrics
from benchmarks.proof_retention.history_audit import ProofAudit,close

ROOT=Path(__file__).resolve().parents[2]
ARMS=('retained','proof')
mean=lambda xs:statistics.mean(xs) if xs else None


def audit_stream(out,forecast,case,arm,plan,odds,head,proof_data):
    table={};trials=zeros=rejected=carry_checks=0;queries={};counters=Counter()
    audit=ProofAudit(proof_data['proofs'],proof_data['removals'],case,odds,head,arm=='proof')
    for row in forecast['rows']:
        ply=row['ply'];ev=read_gz(out/row['evidencePath']);fresh=ev['fresh'];carried=ev['carried']
        arithmetic(fresh,ply,False);arithmetic(carried,ply,True)
        fp,fz,fs=selections(fresh);cp,cz,cs=selections(carried)
        assert row['sampling']['positive']==len(fp) and row['sampling']['zero']==len(fz)
        assert row['carried']==len(carried)
        for r in fresh:audit.arithmetic(r,ply)
        for r in fs:audit.replay(r,ply)
        for r in cs:bank_ref.check(r,dict(case,side=case['side']=='white'),1,odds,head);carry_checks+=1
        counters.update(freshPositive=len(fp),freshZero=len(fz),carriedPositive=len(cp),carriedZero=len(cz))
        before=row['beforeBank'];assert before['trials']==trials and before['live']==len(table)
        assert before['pending']==sum(r['depth']!=ply for r in table.values())
        for r in carried:bank_ref.apply_record(table,r)
        rejected+=len(cz)
        for r in fresh:
            assert r['bankId']==trials
            if r['globalLogWeight'] is not None:table[trials]=dict(id=trials,**{k:r[k] for k in ('fen','repetitions','depth','globalLogWeight')})
            else:zeros+=1
            trials+=1
        after=row['afterBank'];assert after['trials']==trials and after['live']==len(table)
        assert after['initialZeros']==zeros and after['rejected']==rejected
        assert after['current']==sum(r['depth']==ply for r in table.values())
        assert after['pending']+after['current']==len(table) and after['live']+zeros+rejected==trials
        expected,cloud=projection(table,ply)
        for key in ('ess','current','pending'):close(cloud[key],row['cloud'][key])
        assert cloud['complete']==row['cloud']['complete']
        if cloud['scale'] is not None:close(cloud['scale'],row['cloud']['scale'])
        close(row['cloud']['estimateMass'],math.exp(cloud['scale'])*cloud['current']/trials if cloud['scale'] is not None and trials else 0.)
        if row['query']:
            bank_ref.compare(table,ev['bank']);boards=read_gz(out/row['boardsPath'])
            if row['source']=='bank':equal_boards(expected,boards)
            else:close(math.fsum(boards.values()),row['bounds']['current'])
            assert row['source'] in ('exact','partial_exact','bank')
            assert (row['source']=='exact')==row['complete'];queries[ply]=boards
    result=audit.finish();result.update(counters=counters,carryPaths=carry_checks,queries=queries)
    return result


def audit_case(plan,i):
    out=ROOT/plan['output'];spec=plan['cases'][i]
    full=private_case(ROOT/spec['folder'],spec['side'],plan['maxPly']);case=read(out/f'private-{i:02}.json')
    assert case==private_only(full) and all(set(t)=={'ply','seconds'} for t in case['turns'])
    odds=read(ROOT/plan['odds']);head=read(ROOT/plan['head'])['weights'];metrics=Metrics(out/'metrics.so')
    fs={a:read_gz(out/f'forecast-{i:02}-{a}.json.gz') for a in ARMS}
    rows={a:{r['ply']:r for r in f['rows']} for a,f in fs.items()};audits={};stats={}
    lanes=[sorted(lane) for lane in read(out/'hardware.json')['lanes']]
    for a,f in fs.items():
        assert f['arm']==a and f['case']==i and f['affinity'] in lanes
        assert f['peakRssKiB']*1024<plan['resources']['rssGateGiB']*1024**3
        assert [r['ply'] for r in f['rows']]==[t['ply'] for t in case['turns']]
        pd=read_gz(out/f'proofs-{i:02}-{a}.json.gz')
        audits[a]=audit_stream(out,f,case,a,plan,odds,head,pd)
        ratios=[];peak=0;overrun=0
        for r in f['rows']:
            ratios.append(r['seconds']/r['allowance']);peak=max(peak,max(r['memoryPeak'].values()))
            overrun=max(overrun,r['maxAtomicOverrunSeconds'])
            assert sum(d['nodes'] for d in r['depths'])==r['pending']
            close(math.fsum(d['unresolved'] for d in r['depths']),r['bounds']['unresolved'])
            if r['complete']:assert r['bounds']['unresolved']==0
        stats[a]=dict(audit={k:v for k,v in audits[a].items() if k!='queries'},ratios=ratios,memoryPeak=peak,
                      maxAtomicOverrun=overrun,carried=any(r['carried'] for r in f['rows']),
                      fromBank=any(r['source']=='bank' for r in f['rows']),
                      proofHits=f['rows'][-1]['afterSampler']['proofHits'],
                      diagnosticSeconds=sum(r['diagnosticWriteSeconds'] for r in f['rows'])+f['diagnosticProofExportSeconds'])
    board=FowBoard();side=case['side']=='white';turns={t['ply']:t for t in full['turns']};scores=[]
    for frame in read(ROOT/spec['folder']/'replay.json')['frames']:
        ply=frame['ply']
        if ply:board.push_uci(frame['move'])
        if ply not in turns or not rows['retained'][ply]['query']:continue
        assert board.turn==side and observation(board,side)==frame[case['side']]
        native=Counter(turns[ply]['baseline']);entry=dict(case=i,seed=spec['seed'],opponent=spec['opponent'],ply=ply,nativeLive=bool(native),arms={})
        for a in ARMS:
            r=rows[a][ply];positions=audits[a]['queries'][ply];current=bool(positions)
            supported=current and (r['cloud']['complete'] and r['cloud']['ess']>=plan['minimumESS'] if r['source']=='bank'
                                   else r['bounds']['distanceBound']<=plan['maximumUnresolvedFraction'])
            item=dict(current=current,supported=supported,source=r['source'],ess=r['cloud']['ess'],complete=r['complete'])
            if current:item.update(score(metrics,positions,frame[case['side']],side,board,r['source']=='exact'))
            else:item.update(brier=2.,kingBrier=2.,riskBrier=1.,positions=0,missingPenalty=True)
            entry['arms'][a]=item
        if native:entry['native']=score(metrics,native,frame[case['side']],side,board,False)
        scores.append(entry)
    result=dict(passed=True,case=i,stats=stats,scores=scores,affinity=sorted(os.sched_getaffinity(0)))
    save(out/f'audit-case-{i:02}.json',result)


def review(plan,out):
    assert read(out/'protocol.json')==plan and read(out/'preflight.json')['passed']
    pins={**plan['hashes'],**plan['remoteHashes']}
    for name,h in pins.items():assert sha(ROOT/name)==h,name
    sealed=read(out/'sealed.json');audit_seal=read(out/'audit-sealed.json')
    for name,h in {**sealed,**audit_seal}.items():assert sha(out/name)==h,name
    build=read(out/'build.json')
    for name,h in build['libraries'].items():assert sha(out/name)==h,name
    assert sha(out/'combined.cpp')==build['generatedSourceSha256']
    for name,h in build['componentBodies'].items():assert sha(ROOT/name)==h,name
    lanes=[sorted(lane) for lane in read(out/'hardware.json')['lanes']];assert len(set(sum(lanes,[])))==len(sum(lanes,[]))
    records=[read(out/f'audit-case-{i:02}.json') for i in range(len(plan['cases']))]
    for i,r in enumerate(records):assert r['passed'] and r['case']==i and r['affinity'] in lanes
    scores=[s for r in records for s in r['scores']];selected=[s for s in scores if s['nativeLive']]
    costs={};timing={};metrics={};paired={};intervals={}
    for a in ARMS:
        current=sum(s['arms'][a]['current'] for s in selected);supported=sum(s['arms'][a]['supported'] for s in selected)
        late=[s for s in scores if s['ply']>=40]
        costs[a]=dict(nativeLive=len(selected),current=current,supported=supported,
                      currentFraction=current/max(1,len(selected)),supportedFraction=supported/max(1,len(selected)),
                      lateQueries=len(late),lateSupported=sum(s['arms'][a]['supported'] for s in late),
                      lateSupportedFraction=mean([int(s['arms'][a]['supported']) for s in late]) or 0.,
                      counts=dict(sum((Counter(r['stats'][a]['audit']['counters']) for r in records),Counter())))
        ratios=[v for r in records for v in r['stats'][a]['ratios']]
        timing[a]=dict(p95=sorted(ratios)[min(len(ratios)-1,int(.95*len(ratios)))],maximum=max(ratios),
                       memoryPeak=max(r['stats'][a]['memoryPeak'] for r in records),
                       maxAtomicOverrun=max(r['stats'][a]['maxAtomicOverrun'] for r in records),
                       diagnosticSeconds=sum(r['stats'][a]['diagnosticSeconds'] for r in records))
    for a in ('native',*ARMS):
        metrics[a]={k:mean([(s['native'] if a=='native' else s['arms'][a])[k] for s in selected]) for k in ('brier','kingBrier','riskBrier')}
    for a in ('native','retained'):
        groups=defaultdict(list)
        for s in selected:groups[(s['opponent'],s['seed'])].append((s['native'] if a=='native' else s['arms'][a])['brier']-s['arms']['proof']['brier'])
        values=[mean(v) for _,v in sorted(groups.items())];paired[a]=len(values);intervals[a]=interval(values,plan['bootstrapSeed'])
    proof_games=sum(r['stats']['proof']['proofHits']>0 for r in records)
    supported_games={s['case'] for s in selected if s['arms']['proof']['supported']}
    hazard_games={s['case'] for s in selected if s['native']['positiveActions']};hazards=sum(s['native']['positiveActions'] for s in selected)
    c=costs['proof'];b=costs['retained'];m=metrics
    gates=dict(integrity=True,clock=all(t['p95']<=1.1 and t['maximum']<=1.5 for t in timing.values()),
        memory=all(t['memoryPeak']<=plan['serviceMemoryBytes']+plan['memoryOvershootAllowanceBytes'] for t in timing.values()),
        mechanism=proof_games>=4 and sum(r['stats']['proof']['carried'] for r in records)>=4,
        coverage=c['currentFraction']>=.9 and c['supportedFraction']>=.75 and c['lateSupportedFraction']>=.5,
        coverageGain=c['supportedFraction']>=b['supportedFraction']+.10,
        representative=len(supported_games)==len(records) and hazards>=20 and len(hazard_games)>=4,
        predictive=bool(intervals['native'][0] is not None and intervals['native'][0]>0 and m['proof']['brier']<=.99*m['native']['brier'] and
                        m['proof']['kingBrier']<=m['native']['kingBrier'] and m['proof']['riskBrier']<=m['native']['riskBrier']+.005),
        controlNoninferiority=all(m['proof'][k]<=m['retained'][k] for k in ('brier','kingBrier')) and m['proof']['riskBrier']<=m['retained']['riskBrier']+.005)
    return dict(passed=all(gates.values()),gates=gates,cost=costs,timing=timing,metrics=metrics,
                comparatorMinusProofBrier95=intervals,pairedFamilies=paired,proofGames=proof_games,
                supportedGames=len(supported_games),hazards=hazards,hazardGames=len(hazard_games),
                sourcePins=len(pins),sealedFiles=len(sealed),auditFiles=len(audit_seal),scores=scores,
                sourceRows=sum(r['stats'][a]['audit']['sourceRows'] for r in records for a in ARMS),
                sourcePathChecks=sum(r['stats'][a]['audit']['replayedSources'] for r in records for a in ARMS),
                carriedPathChecks=sum(r['stats'][a]['audit']['carryPaths'] for r in records for a in ARMS),
                proofCertificates=sum(r['stats']['proof']['audit']['proofs'] for r in records),playingStrength=False,
                interpretation='Both arms retain completed histories with the same model, exact schedule and clock. Only fresh-proposal contradiction sharing differs. Every proof/weight/lineage and selected private paths audited; late source partitions are not fully enumerated. Deadline-stopped estimates and empirical pending bounds do not guarantee true-posterior coverage. No automatic games or default change.')
