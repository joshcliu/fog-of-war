"""Freeze one fresh, prediction-only root-weighting qualification before dispatch."""
from copy import deepcopy
from datetime import datetime,timezone
import hashlib,json,re,subprocess
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
def read(path):return json.loads((ROOT/path).read_text())
def sha(path):return hashlib.sha256((ROOT/path).read_bytes()).hexdigest()
def save(path,value):
    with (ROOT/path).open('x') as f:json.dump(value,f,indent=2);f.write('\n')


def main():
    identity='sketch5-root-weighting-qualification-2026-11-13-v1'
    output='results/'+identity;now=datetime.now(timezone.utc).isoformat()
    names={k:'benchmarks/plans/'+identity+'-'+k+'.json' for k in ('portable','collection','analysis')}
    main_path='benchmarks/plans/'+identity+'.json'
    assert not any((ROOT/p).exists() for p in [main_path,*names.values(),output])
    contract=read('results/local-root-weighting-contract-2026-11-13-v1/review.json');assert contract['passed']
    bridge=read('results/root-weighting-preparation-2026-11-13/fixture-equivalence.json');assert bridge['passed']
    equivalent={r['old']:r for r in bridge['rows']}
    portable=read('benchmarks/plans/local-raw-root-scorer-2026-11-13-v1.json')
    for field in ('id','output'):portable[field]=(identity+'-portable') if field=='id' else output+'/portable'
    portable.update(registeredAt=now,seed=2101133701,resources=dict(host='sketch5',threads=1,device='cpu',computeLock=True),
        dataScope='Four already-used fit-fixture streams from two old training games. No fresh qualification labels or new model fit.',
        gate='Original raw conditional probabilities and private encoder match Torch; exact masks, atomic deadlines, duplicate/permutation parity and 256-root latency <=250ms.')
    for row in portable['streams']:
        old=row['path'];new='results/sketch5-inventory-learning-2026-11-13-v1/data/'+Path(old).name
        r=equivalent[old];assert r['arraysIdentical'] and r['new']==new
        assert sha(old)==row['sha256']==r['oldSha256'] and sha(new)==r['newSha256']
        portable['hashes'].pop(old);portable['hashes'][new]=r['newSha256'];row.update(path=new,sha256=r['newSha256'])
    collection=read('benchmarks/plans/sketch5-submission-composition-2026-11-13-v1.json')
    collection.update(id=identity+'-collection',output=output+'/collection',registeredAt=now,wallSeconds=10800,
        hypothesis='Fresh unchanged-release private-history/root collection for a separately gated prediction task. No learned policy is played.',
        selectionRule='Every declared game is retained. Scores describe the unchanged release and do not select a model or prove a new policy. Parent prediction gates are frozen separately.',
        exclusionRule='The collected playing policy is the exact frozen archive. No model, search, root or timing changes.')
    seeds=[]
    for game in collection['games']:
        old=game['seed'];offset=old-(101210001 if game['stage']=='safety' else 101220001)
        seed=(2101134001 if game['stage']=='safety' else 2101135001)+offset
        game['seed']=seed;game['id']=game['id'].replace(str(old),str(seed));seeds.extend([seed,seed+1000000])
    pattern=r'\b(?:'+'|'.join(str(s) for s in sorted(set(seeds+[2101133701,2101133801])))+r')\b'
    found=subprocess.run(['rg','-l','--glob','*.json',pattern,'benchmarks/plans'],cwd=ROOT,capture_output=True,text=True)
    assert found.returncode==1,'Reserved seed collision: '+found.stdout
    analysis=read('benchmarks/plans/local-submission-root-likelihood-2026-11-13-v1.json')
    analysis.update(id=identity+'-analysis',output=output+'/evaluation',registeredAt=now,wallSeconds=1200,
        resources=dict(host='sketch5',threads=1,computeSlot=True),bootstrapSeed=2101133801,
        hypothesis='Frozen raw24 models weight retained roots on fresh own-policy games; no generated boards, training, search or actions.',
        selection='All72fresh normal-clock games, all private decisions, preregistered ply24/hidden/multiple-placement metric subset. Both raw seeds; no checkpoint selection.',
        stoppingRule='Stop on any private-input, source, execution or probability integrity error. Parent gate determines qualification; no rerolls or automatic strength games.')
    analysis['models']=[m for m in analysis['models'] if m['arm']=='raw']
    analysis['gameFolders']=[output+'/collection/'+g['id']+'/game' for g in collection['games'] if g['stage']=='population']
    analysis['hashes']={p:h for p,h in analysis['hashes'].items() if not p.startswith('results/sketch5-submission-composition-') and '/budget-210113' not in p}
    for child in (portable,collection,analysis):
        for path,digest in child['hashes'].items():assert sha(path)==digest,path
    plan=dict(id=identity,status='registered',registeredAt=now,runner='benchmarks/root_weighting/qualification_study.py',
        output=output,resourceProfile='learning-rss-v1',python='.venv-attacker-v1/bin/python',
        gamePython=collection['python'],wallSeconds=14400,collectionWallSeconds=10800,
        portablePlan=names['portable'],collectionPlan=names['collection'],analysisPlan=names['analysis'],
        hypothesis='Raw neural likelihoods can improve the finite-root prior without generating, pruning or inserting boards. This is a distinct role from the failed inventory-generation experiment.',
        modelChoice='Both fixed original raw24 seeds, simpler unconditioned decoder. Not chosen by which seed won the diagnostic. If both pass, lower seed2101132001 is fixed for later integration.',
        modelNames=[m['name'] for m in analysis['models']],uniformFraction=.5,minimumPly=24,
        gate=dict(modelNames=[m['name'] for m in analysis['models']],minimumRelativeHiddenBrierGain=.02,
            minimumPairs=24,minimumContexts=1000,minimumPresentContexts=300),
        gateDescription='Both models must improve hidden Brier at least2% vs uniform-root and duplicate-structure controls, each paired95 lower bound >0; occupied Brier and represented-truth NLL must not regress. Minimum coverage plus clean private/provenance and Linux scorer checks.',
        analysisCaveat='Conditional placement NLL covers only roots already containing truth. Paired units are opponent/seed color pairs, not individual positions. Collector results are not candidate strength scores. Analyzer reports descriptive metrics; this preregistered parent applies the qualification gate.',
        resources=dict(maximumGameWorkers=24,logicalCpusPerGame=4,startupSlots=2,workerRssGiB=8,aggregateRssGiB=64,device='cpu',threadsPerInference=1,sourceLock=True,childComputeLocks=True),
        selectionRule='Finish all games and both models before one gate decision. No tuning, seed replacement, selective omission or score-picked model. A pass permits integration design only; a new safety and strength protocol is required.',
        stoppingRule='Preserve any failure. No duplicate/retried stage. Do not dispatch until prior source owner is verified terminal and its closed outputs audited.',
        automaticStrengthGames=False,defaultChanged=False,arenaUpload=False,newPlayingPolicy=False,generationGateChanged=False,
        hashes={},remoteHashes={**collection['remoteHashes'],'.venv-attacker-v1/bin/python':'a2f33a6e006989270f4340528eb61f8f97366e00a5d1b602ac8672ea44fc56ae'})
    for kind,child in [('portable',portable),('collection',collection),('analysis',analysis)]:
        save(names[kind],child);plan['hashes'].update(child['hashes']);plan['hashes'][names[kind]]=sha(names[kind])
    extra=['benchmarks/root_weighting/register.py','benchmarks/root_weighting/contracts.py','benchmarks/root_weighting/qualification_study.py',
           'scripts/learning/root_weighting_worker.py','scripts/remote_root_weighting.py','scripts/remote_root_weighting_status.py',
           'benchmarks/submission_analysis/root_likelihood_review.py','benchmarks/plans/local-root-weighting-contract-2026-11-13-v1.json',
           'results/local-root-weighting-contract-2026-11-13-v1/review.json']
    extra.extend(['results/root-weighting-preparation-2026-11-13/fixture-equivalence.json',
                  'results/root-weighting-preparation-2026-11-13/draft-registration-failure.json'])
    for path in extra:plan['hashes'][path]=sha(path)
    save(main_path,plan)
    print(json.dumps(dict(protocol=main_path,sourcePins=len(plan['hashes']),remotePins=len(plan['remoteHashes']),
        safetyGames=6,predictionCollectionGames=72,modelNames=plan['modelNames'],maximumWorkers=24),indent=2))


if __name__=='__main__':main()
