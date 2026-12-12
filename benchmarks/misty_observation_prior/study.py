"""One-step private-observation forecasting; predictions sealed before labels.

The fixed native heuristic is not fitted here. All three distributions share
the same retained support and hypothetical successor states. Referee truth is
opened only by the final scoring process, never the prediction process.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import json
import math
from pathlib import Path
import random
import statistics
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job,save,sha

ARMS=('distinct','uniform_moves','private_prior')
OTHER='OTHER'; END='END'; FLOOR=.01


def policy(binary, fens):
    start=time.monotonic()
    p=subprocess.run([str(binary)],input='\n'.join(fens)+'\n',text=True,
                     capture_output=True,check=True,timeout=15)
    rows=[json.loads(line) for line in p.stdout.splitlines()]
    assert len(rows)==len(fens) and not p.stderr
    return rows,time.monotonic()-start


def distribution(states, labels):
    result=defaultdict(float)
    for key,mass in states.items():result[labels[key]]+=(1-FLOOR)*mass
    result[OTHER]=FLOOR
    assert abs(sum(result.values())-1)<1e-10
    return dict(result)


def score(dist,label):
    bucket=label if label in dist else OTHER
    p=dist[bucket]
    assert 0<p<=1 and abs(sum(dist.values())-1)<1e-10
    return dict(logLoss=-math.log(p),brier=1-2*p+sum(x*x for x in dist.values()),
                probability=p,bucket=bucket)


def contracts(binary):
    import chess
    from referee import FowBoard,fow_moves,observation
    hidden=['r6k/8/8/8/8/8/8/K7 w - - 0 1','1r5k/8/8/8/8/8/8/K7 w - - 0 1']
    fens=hidden+[FowBoard(f).mirror().fen(en_passant='xfen') for f in hidden]
    fens += [chess.STARTING_FEN,'4k3/P7/8/8/8/8/8/4K3 w - - 0 1',
             'r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1',
             '4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1']
    rows,_=policy(binary,fens)
    for fen,row in zip(fens,rows,strict=True):
        b=FowBoard(fen);moves=row['moves']; n=len(moves)
        assert row['observation']==observation(b,b.turn)
        assert sorted(m['uci'] for m in moves)==sorted(m.uci() for m in fow_moves(b))
        assert abs(sum(m['probability'] for m in moves)-1)<1e-12
        assert all(math.isfinite(m['score']) and m['probability']>=.2/n-1e-12 for m in moves)
    assert rows[0]==rows[1] and rows[2]==rows[3], 'Hidden state leaked into prior'
    labels={'a':'visible1','b':'visible1','c':'visible2'}
    d=distribution({'a':.25,'b':.25,'c':.5},labels)
    assert abs(d['visible1']-.495)<1e-12 and d[OTHER]==.01
    assert score(d,'unseen')['bucket']==OTHER
    assert score(d,'visible2')['probability']==d['visible2']
    e=distribution({'a':1/3,'b':1/3,'c':1/3},labels)
    assert abs(e['visible1']-.66)<1e-12
    assert score(d,'visible2')['logLoss']<score(e,'visible2')['logLoss']
    return dict(passed=True,fixtures=len(fens),hiddenObservationInvarianceBothColors=True,
                distinctVersusTransitionMassChecked=True,coarsenedScoresChecked=True,strengthEvidence=False)


def export(plan,out):
    from benchmarks.misty_belief_rules_audit.redundancy import private_fixture
    emitted=[]
    for index,c in enumerate(plan['cases']):
        wire,own=private_fixture(ROOT/c['replay'],c['color'])
        rows={r['ply']:r for r in map(json.loads,(ROOT/c['metrics']).read_text().splitlines())}
        queries=[]
        for q in c['queries']:
            ply,origin=q['ply'],q['rootPly'];row,old=rows[ply],rows[origin]
            assert row['enumerationComplete'] and old['enumerationComplete']
            assert row['currentWorlds']==q['expectedPreWorlds']
            assert len(set(old['roots']))==len(old['roots'])==old['currentWorlds']
            assert row['move']==own[ply] and origin in (ply,ply-2)
            queries.append(dict(ply=ply,rootPly=origin,expectedPreWorlds=q['expectedPreWorlds'],
                roots=old['roots'],recordedCurrentRoots=row['roots'],currentMove=own[ply],
                reconstructionMove=own[origin],censored=ply+1 not in wire,
                observations=[wire[i] for i in range(min(ply+1,max(wire))+1)]))
        path=out/(c['id']+'.json')
        save(path,dict(id=c['id'],color=c['color'],seed=1990101+index,queries=queries,privateInputsOnly=True))
        emitted.append(dict(id=c['id'],queries=len(queries),sha256=sha(path)))
    return dict(passed=True,cases=emitted,strengthEvidence=False)


def predict(features,binary,out,seconds):
    import chess
    from referee import FowBoard,fow_moves,observation,outcome
    from benchmarks.misty_fallback_knowledge.support_audit import reconstruct
    from benchmarks.misty_continuation.probe import continued,native_advance
    from benchmarks.misty_deadline_contract.adapter import LedgerEnumerator
    from benchmarks.misty_bridge.adapter import PrivateHistory
    start=time.monotonic();deadline=start+seconds;side=features['color']=='white'
    forecasts=[]; invariant={}
    for q in features['queries']:
        begin=time.monotonic(); assert begin<deadline
        ply,origin,obs=q['ply'],q['rootPly'],q['observations']
        if q['censored']:
            forecasts.append(dict(ply=ply,censored=True));continue
        history=PrivateHistory(side);parsed=[history.accept(o) for o in obs]
        enum=LedgerEnumerator(side,features['seed'],initial_fens=q['roots'])
        native_advance(enum,deadline)
        if origin==ply:worlds={f:FowBoard(f) for f in q['roots']}
        else:
            worlds,_=reconstruct(q['roots'],q['reconstructionMove'],obs[origin:ply+1],side,deadline)
            enum.update_own_move(chess.Move.from_uci(q['reconstructionMove']),parsed[origin+1])
            enum.update_opp_move(parsed[origin+2])
        assert native_advance(enum,deadline)==set(worlds)
        assert len(worlds)==q['expectedPreWorlds'] and set(q['recordedCurrentRoots'])<=set(worlds)
        parents={};observation_only=set();move=chess.Move.from_uci(q['currentMove'])
        for board in worlds.values():
            assert observation(board,side)==obs[ply] and board.turn==side
            assert move in fow_moves(board)
            after=board.copy(stack=False);after.push(move)
            if observation(after,side)!=obs[ply+1]:continue
            fen=after.fen(en_passant='xfen');observation_only.add(fen)
            if continued(after):parents[fen]=after
        enum.update_own_move(move,parsed[ply+1])
        assert native_advance(enum,deadline)==observation_only
        if not parents:
            forecasts.append(dict(ply=ply,censored=False,emptySupport=True,
                predictions={a:{OTHER:1.} for a in ARMS},parentWorlds=0,
                droppedByContinuation=len(observation_only),seconds=time.monotonic()-begin));continue
        fens=sorted(parents);model,model_seconds=policy(binary,fens)
        labels={};mass={a:defaultdict(float) for a in ARMS};transitions=0
        for fen,row in zip(fens,model,strict=True):
            board=parents[fen]; assert time.monotonic()<deadline
            legal={m.uci():m for m in fow_moves(board)}
            assert row['observation']==observation(board,not side)
            assert set(legal)=={r['uci'] for r in row['moves']}
            fingerprint=tuple(sorted((r['uci'],r['score'],r['probability']) for r in row['moves']))
            key=(row['observation'],tuple(sorted(legal)))
            if key in invariant:assert invariant[key]==fingerprint,'Hidden-state policy mismatch'
            invariant[key]=fingerprint
            if not legal:
                labels[fen]=END
                for a in ['uniform_moves','private_prior']:mass[a][fen]+=1/len(parents)
                continue
            assert abs(sum(r['probability'] for r in row['moves'])-1)<1e-12
            for r in row['moves']:
                assert r['probability']>=.2/len(legal)-1e-12
                after=board.copy(stack=False);after.push(legal[r['uci']])
                endfen=after.fen(en_passant='xfen')
                # No full hidden trajectory is available for repetition. Its
                # unpredicted ending is still scored under the declared buckets.
                label=END if outcome(after,Counter()) else observation(after,side)
                if endfen in labels:assert labels[endfen]==label
                labels[endfen]=label;transitions+=1
                mass['uniform_moves'][endfen]+=1/(len(parents)*len(legal))
                mass['private_prior'][endfen]+=r['probability']/len(parents)
        mass['distinct']={fen:1/len(labels) for fen in labels}
        assert set(mass['distinct'])==set(mass['uniform_moves'])==set(mass['private_prior'])
        for a in ARMS:assert abs(sum(mass[a].values())-1)<1e-10
        forecasts.append(dict(ply=ply,censored=False,emptySupport=False,
            predictions={a:distribution(mass[a],labels) for a in ARMS},
            parentWorlds=len(parents),droppedByContinuation=len(observation_only)-len(parents),
            distinctSuccessors=len(labels),transitions=transitions,
            modelSeconds=model_seconds,seconds=time.monotonic()-begin))
    value=dict(id=features['id'],color=features['color'],forecasts=forecasts,
               opponentPrivateInformationSets=len(invariant),strengthEvidence=False)
    save(out/'sealed-predictions.json',value)
    return dict(passed=True,id=features['id'],queries=len(forecasts),
        predictionSha256=sha(out/'sealed-predictions.json'),seconds=time.monotonic()-start,strengthEvidence=False)


def aggregate(plan,out):
    from benchmarks.misty_belief_rules_audit.redundancy import private_fixture
    root=out.parent; all_rows=[]; seals={}; groups=defaultdict(list);censored=0
    for c in plan['cases']:
        path=root/c['id']/'sealed-predictions.json';seals[c['id']]=sha(path)
        predictions=json.loads(path.read_text())
        wire,_=private_fixture(ROOT/c['replay'],c['color'])
        for f in predictions['forecasts']:
            if f['censored']:censored+=1;continue
            assert f['ply']+1 in wire
            label=wire.get(f['ply']+2,END)
            row=dict(id=c['id'],family=c['family'],seed=c['sourceSeed'],color=c['color'],
                ply=f['ply'],label=label,scores={a:score(f['predictions'][a],label) for a in ARMS},
                emptySupport=f['emptySupport'],parentWorlds=f['parentWorlds'],
                modelSeconds=f.get('modelSeconds',0),forecastSeconds=f['seconds'],
                droppedByContinuation=f['droppedByContinuation'])
            all_rows.append(row);groups[(c['family'],c['sourceSeed'])].append(row)
    save(out/'scored-queries.json',all_rows)
    assert all(sha(root/k/'sealed-predictions.json')==v for k,v in seals.items())
    means={key:{a:{m:statistics.mean(r['scores'][a][m] for r in rows)
                       for m in ['logLoss','brier']} for a in ARMS} for key,rows in groups.items()}
    families=sorted({c['family'] for c in plan['cases']})
    family_means={f:{a:{m:statistics.mean(v[a][m] for (fam,_),v in means.items() if fam==f)
                            for m in ['logLoss','brier']} for a in ARMS} for f in families}
    overall={a:{m:statistics.mean(v[a][m] for v in family_means.values())
                for m in ['logLoss','brier']} for a in ARMS}
    intervals={};rng=random.Random(plan['bootstrapSeed'])
    for baseline in ['distinct','uniform_moves']:
        draws=[]
        for _ in range(plan['bootstrapReplicates']):
            fs=[]
            for family in families:
                values=[v[baseline]['logLoss']-v['private_prior']['logLoss']
                        for (f,_),v in means.items() if f==family]
                fs.append(statistics.mean(rng.choices(values,k=len(values))))
            draws.append(statistics.mean(fs))
        draws.sort();n=len(draws)
        intervals[baseline]=[draws[int(.025*n)],draws[int(.975*n)]]
    gains={a:1-overall['private_prior']['logLoss']/overall[a]['logLoss']
           for a in ['distinct','uniform_moves']}
    unknown=sum(r['scores']['distinct']['bucket']==OTHER for r in all_rows)
    checks=dict(enoughQueries=len(all_rows)>=plan['gate']['minimumQueries'],
        enoughGroups=all(sum(k[0]==f for k in means)>=plan['gate']['minimumGroupsPerFamily'] for f in families),
        noEmptyForecasts=not any(r['emptySupport'] for r in all_rows),
        unknownRate=unknown/max(1,len(all_rows))<=plan['gate']['maximumOtherRate'],
        gains=all(v>=plan['gate']['minimumRelativeLogLossGain'] for v in gains.values()),
        pairedIntervals=all(v[0]>0 for v in intervals.values()),
        brierNoninferior=all(overall['private_prior']['brier']<=overall[a]['brier'] for a in ['distinct','uniform_moves']),
        perFamilyNoninferior=all(v['private_prior']['logLoss']<=min(v[a]['logLoss'] for a in ['distinct','uniform_moves'])+plan['gate']['maximumFamilyLogLossRegression'] for v in family_means.values()))
    return dict(passed=True,mechanismPassed=all(checks.values()),checks=checks,
        completedGames=len(plan['cases']),scoredQueries=len(all_rows),censoredQueries=censored,
        groups=len(means),overall=overall,byFamily=family_means,relativeLogLossGains=gains,
        pairedBootstrap95Gain=intervals,otherLabels=unknown,
        continuationRemoved=sum(r['droppedByContinuation'] for r in all_rows),
        medianModelSeconds=statistics.median(r['modelSeconds'] for r in all_rows),
        maximumForecastSeconds=max(r['forecastSeconds'] for r in all_rows),
        sealedPredictionHashes=seals,strengthEvidence=False)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--plan',type=Path)
    parser.add_argument('--stage',choices=['contracts','export','predict','aggregate'])
    parser.add_argument('--features',type=Path);parser.add_argument('--binary',type=Path)
    parser.add_argument('--output',type=Path);parser.add_argument('--seconds',type=float,default=90.)
    args=parser.parse_args()
    if args.stage:
        if args.stage=='contracts':value=contracts(args.binary)
        elif args.stage=='predict':value=predict(json.loads(args.features.read_text()),args.binary,args.output,args.seconds)
        else:
            plan=json.loads(args.plan.read_text())
            value=export(plan,args.output) if args.stage=='export' else aggregate(plan,args.output)
        save(args.output/'result.json',value); print(json.dumps(value),flush=True);return
    with locked_job(args.plan) as job:
        binary=job.out/'opponent-policy'; base=[job.runtime['pythonPath'],__file__]
        job.run('build',['clang++','-O2','-std=c++17','-pthread',
            ROOT/'benchmarks/misty_observation_prior/policy.cpp','-o',binary],180)
        save(job.out/'binary.json',dict(path=str(binary),sha256=sha(binary)))
        for stage in ['contracts','export']:
            job.run(stage,[*base,'--plan',args.plan.resolve(),'--stage',stage,
                '--binary',binary,'--output',job.out/stage],90)
        for c in job.plan['cases']:
            job.run(c['id'],[*base,'--stage','predict','--features',job.out/'export'/(c['id']+'.json'),
                '--binary',binary,'--output',job.out/c['id'],'--seconds',job.plan['caseSeconds']],job.plan['caseSeconds']+5)
        job.run('aggregate',[*base,'--plan',args.plan.resolve(),'--stage','aggregate',
                '--output',job.out/'aggregate'],120)
        result=json.loads((job.out/'aggregate/result.json').read_text());save(job.out/'gate.json',result)
        save(job.out/'completion-audit.json',dict(passed=True,processes=len(job.state['attempts']),
            sourcePins=len(job.plan['hashes']),binarySha256=sha(binary),failures=0,
            completedAt=datetime.now(timezone.utc).isoformat(),strengthEvidence=False))


if __name__=='__main__':main()
