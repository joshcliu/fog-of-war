"""Fixed-work shadow comparisons at real future v7 decisions on Sketch5."""
from contextlib import ExitStack
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import json
import os
import random
import shutil
import subprocess
import sys
import time
from statistics import median, mean

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.v8_head_to_head import preparation as old
from benchmarks.v8_forecast_cache import build, predictions, score_order
from benchmarks.v6_forced_pairs.family import lab

base, live = old.base, old.live
read,save=old.read,old.save
PARITY=("move","strategy","iterations","expansions","positions","rootWorlds","decisionSource","stockfishCalls")


def environment(p):
    os.environ.update(FOW_TACTICAL32="tactical",FOW_STREAMED_SEARCH="0",FOW_PRIOR_MODEL=str(ROOT/p["frozenExperiment"]/"model"),
        FOW_PRIOR_PYTHON=str(ROOT/p["modelPython"]),FOW_PRIOR_SCRIPT=str(ROOT/"benchmarks/v6_tactical_sampler/server.py"),
        OMP_NUM_THREADS="1",OPENBLAS_NUM_THREADS="1",MKL_NUM_THREADS="1")


def private_events(game,side):
    color=live.COLORS[side]; events=[]
    for ply,frame in enumerate(game.frames):
        events.append(frame[color])
        if ply<len(game.trace) and ply%2==side:events.append(game.trace[ply]["move"])
    return events


def plan_command(arm,move,paths,budget):
    return " ".join(map(str,["CACHEPLAN",arm,move,budget,len(paths),*(x for row in paths for x in row)]))


def audit_future(game,parent,side,order):
    measurements=[]; signature=None; reference=None
    for arm in order:
        with ExitStack() as scope:
            peer,receipt=parent[side].snapshot()
            scope.callback(peer.close)
            if signature is None:signature=receipt
            assert receipt==signature
            assert lab(peer.workers[0],"CACHEMEASURE "+str(arm))=={"armed":True}
            shadow=deepcopy(game)
            actors=list(parent);actors[side]=peer
            row,failed=live.decide(shadow,actors)
            if failed:raise RuntimeError("shadow failure: "+str(failed))
            if live.commit(shadow,row):raise RuntimeError("shadow illegal or time forfeit")
            key={k:row.get(k) for k in PARITY}
            if reference is None:reference=key
            assert reference==key,(reference,key)
            if row["decisionSource"]=="search" and int(row.get("iterations",0))!=34:
                raise RuntimeError(f"fixed-work decision incomplete: {row.get('iterations')}")
            measurements.append(dict(arm=arm,move=row["move"],work=key,construct=row.get("constructionSeconds",0.),
                         search=row.get("searchSeconds",0.),hits=row.get("menuHits",0),queries=row.get("menuQueries",0),
                         constructionHits=row.get("constructionHits",0),
                         replySeconds=row['replySeconds'],beliefSeconds=row.get('beliefSeconds',0.),bank=row['bank']))
    return dict(signature=signature,rows=measurements)


def worker(p,dest):
    environment(p); spec=read(dest/"spec.json");side=spec["side"]; seed=spec["seed"]
    table=read(ROOT/p["output"]/"forecast.json")["rows"]
    with ExitStack() as scope:
        actors=old.players(p,dest,scope,spec,seed,False)
        g=live.Game();origin_ply=2*(spec["turn"]-1)+side
        outcome=live.play(g,actors,origin_ply)
        record=dict(spec=spec,originPly=origin_ply,arms={},future=[],early=outcome)
        if outcome:
            if outcome.get("failedSide"):raise RuntimeError(str(outcome))
            save(dest/"audited.json",record);return
        row,fail=live.decide(g,actors)
        if fail:raise RuntimeError(str(fail))
        record["sealed"]=row["move"];record["bank"]=g.clocks[side]
        if actors[side].context is None or row['decisionSource']!='search' or g.clocks[side]<3.:
            record['abstained']='busy, depleted or low clock';save(dest/"audited.json",record);return
        events=private_events(g,side);record["prefixDigest"]=sha256(json.dumps(events).encode()).hexdigest()
        keys=predictions.private_keys(live.COLORS[side],events,spec["turn"],row["move"])
        record["seenPrefix"]=json.dumps([1,2,*keys[2]],separators=(',',':')) in table
        record["context"]=[*keys[1],keys[2][-1]]
        order=list(range(4));rng=random.Random(seed);rng.shuffle(order)
        for arm in order:
            start=time.monotonic();cpu=time.process_time()
            paths=predictions.offer(table,live.COLORS[side],events,spec["turn"],row["move"])
            if arm<2:paths=[x for x in paths if x[3]=="-"]
            cmd=plan_command(arm,row["move"],paths,max(0,.475-(time.monotonic()-start)))
            response=lab(actors[side].workers[0],cmd);charged=time.monotonic()-start
            if charged>.5:raise RuntimeError(f"preparation credit exceeded {charged} arm {arm}")
            record["arms"][arm]=dict(**response,charged=charged,wrapperCpu=time.process_time()-cpu,
                                      remaining=.5-charged,paths=paths)
        # Five separate unplayed shadow arms leave the actual two-turn trajectory ordinary.
        fail=live.commit(g,row)
        if fail:raise RuntimeError(str(fail))
        for horizon in (1,2):
            outcome=live.play(g,actors,origin_ply+2*horizon)
            if outcome:
                if outcome.get("failedSide"):raise RuntimeError(str(outcome))
                record['early']=outcome;break
            if g.seat!=side:raise RuntimeError("misaligned future turn")
            # This label becomes available only after the ordinary parent has reached the next decision.
            color=live.COLORS[side]
            observed=[g.frames[origin_ply+1][color],g.frames[origin_ply+2][color],"-","-","-"]
            if horizon==2:
                observed[2:]=[g.frames[origin_ply+3]["move"],g.frames[origin_ply+3][color],g.frames[origin_ply+4][color]]
            if actors[side].context is None:
                record['future'].append(dict(skipped="busy ordinary supervisor",horizon=horizon,observed=observed))
            else:
                orders=[]
                for _ in range(p["repetitions"]):
                    roworder=[-1,0,1,2,3];rng.shuffle(roworder);orders+=roworder
                record['future'].append(dict(horizon=horizon,observed=observed,**audit_future(g,actors,side,orders)))
            if horizon==1:
                row,fail=live.decide(g,actors)
                if fail or live.commit(g,row):raise RuntimeError("ordinary parent failed")
        live.log_game(dest,"parent",g,record['early'] or dict(result="*",reason="measurement horizon"))
        save(dest/"audited.json",record)


def roster(p):
    return [dict(id=f"{o}-{i:02}",opponent=o,side=i%2,turn=(2,4,6,8)[(i//2)%4],
                 seed=p["firstSeed"]+j*1000+i) for j,o in enumerate(old.RIVALS) for i in range(24)]


def forecast_audit(rows):
    # Swap histories only among identical current observations, sealed actions, colors
    # and own turns. Swaps are fixed by seed and cannot use observed outcomes.
    by_context={}
    for r in sorted(rows,key=lambda row:row['spec']['seed']):
        if 'context' in r:by_context.setdefault(tuple(r['context'][:-1]),[]).append(r)
    comparisons=[]
    for group in by_context.values():
        for i,r in enumerate(group):
            others=group[i+1:]+group[:i]
            donor=next((x for x in others if x['context'][-1]!=r['context'][-1]),None)
            for horizon in (1,2):
                arm=str(2*(horizon-1))
                def paths(owner):
                    return [x for x in owner['arms'][arm]['paths'] if (x[3]=='-')==(horizon==1)]
                observed=next((t['observed'] for t in r['future'] if t['horizon']==horizon),None)
                own=paths(r)
                comparisons.append(dict(origin=r['spec']['id'],opponent=r['spec']['opponent'],seen=r['seenPrefix'],
                    horizon=horizon,mass=sum(x[0] for x in own),ended=observed is None,
                    hit=any(x[1:]==observed for x in own),
                    shuffledHit=any(x[1:]==observed for x in paths(donor)) if donor else None,
                    donor=donor['spec']['id'] if donor else None))
    return comparisons


def analyze(p,rows):
    assignments=[]
    for r in rows:
        gains={a:0. for a in range(4)}
        gross={a:0. for a in range(4)}
        hits={a:0 for a in range(4)}
        root_hits={a:0 for a in range(4)}
        for t in r['future']:
            if 'rows' not in t:continue
            cold=median(z['construct'] for z in t['rows'] if z['arm']==-1)
            for a in gains:
                m=[z for z in t['rows'] if z['arm']==a]
                gains[a]+=cold-median(z['construct'] for z in m)
                gross[a]+=median(z['search'] for z in t['rows'] if z['arm']==-1)-median(z['search'] for z in m)
                hits[a]+=m[0]['hits']
                root_hits[a]+=m[0]['constructionHits']
        assignments.append(dict(id=r['spec']['id'],opponent=r['spec']['opponent'],side=r['spec']['side'],
                            gains=gains,searchGain=gross,hits=hits,constructionHits=root_hits,
                            cost={a:r['arms'].get(str(a),{}).get('charged',0) for a in gains}))
    def compare(a,b=None):
        strata=[[r['gains'][a]-(0 if b is None else r['gains'][b]) for r in assignments if r['opponent']==o]
                for o in old.RIVALS]
        rng=random.Random(p["bootstrapSeed"]); draws=sorted(mean(mean(rng.choices(s,k=len(s))) for s in strata) for _ in range(10000))
        # Five preregistered claims: conservative simultaneous two-sided 99% intervals.
        return dict(seconds=mean(map(mean,strata)),simultaneousInterval=[draws[49],draws[9949]])
    stats=dict(one=compare(0),two=compare(2),oneOverReach=compare(0,1),twoOverReach=compare(2,3),twoOverOne=compare(2,0))
    def passed(h):
        return stats[h]['seconds']>=.05 and stats[h]['simultaneousInterval'][0]>0 and stats[h+'OverReach']['simultaneousInterval'][0]>0
    two=passed('two') and stats['twoOverOne']['simultaneousInterval'][0]>0
    return dict(origins=len(assignments),rows=assignments,stats=stats,forecastAudit=forecast_audit(rows),
                armSummary={a:dict(meanCharged=mean(r['cost'][a] for r in assignments),
                    meanSearchSaving=mean(r['searchGain'][a] for r in assignments),
                    meanNetSearchSaving=mean(r['searchGain'][a]-r['cost'][a] for r in assignments),
                    matchedRequests=sum(r['hits'][a] for r in assignments),
                    constructionHits=sum(r['constructionHits'][a] for r in assignments)) for a in range(4)},
                selected=('two' if two else 'one' if passed('one') else None))


def main(p,path):
    out=ROOT/p["output"];prev=ROOT/p["parentStudy"]/"native"
    with base.bank.compute_slot(p['id']):
        if out.exists():raise FileExistsError(out)
        for name,expected in (p['hashes']|p['remoteHashes']).items():
            if base.digest(ROOT/name)!=expected:raise ValueError('pin changed '+name)
        out.mkdir();save(out/"protocol.json",p)
        native=out/"native";native.mkdir()
        # Reuse qualified external opponent wrappers. All preparation tables are private to our focal worker.
        for name in ('auxiliary','misty'):
            (native/name).symlink_to((prev/name).resolve(),target_is_directory=True)
        manifest=build.build(native,prev/'sources')
        save(out/'build.json',manifest)
        eval_result=score_order.run(out,native/'sources',ROOT/p['stockfish'])
        # The local score-order rejection already selected deterministic products for all platforms.
        save(out/'linux-score-gate.json',dict(reusable=eval_result['scoresMayBeReused'],
             differing=eval_result['differentScores'],total=eval_result['comparisons']))
        shutil.copy2(ROOT/p['forecast'],out/'forecast.json')
        allocation=base.bank.shared.hardware(p['resources'],p['resources']['maximumWorkers'])
        lanes=base.bank.shared.bounded.LANES=allocation['lanes']
        save(out/'allocation.json',allocation)
        contract=subprocess.run([sys.executable,'-Bu',str(HERE/'contracts.py'),str(path),str(out),'linux'],
                         text=True,capture_output=True)
        (out/'contract.stdout').write_text(contract.stdout);(out/'contract.stderr').write_text(contract.stderr)
        contract.check_returncode()
        specs=roster(p);random.Random(p['firstSeed']).shuffle(specs)
        save(out/'roster.json',specs)
        def work(spec,lane):
            dest=out/'origins'/spec['id'];dest.mkdir(parents=True);save(dest/'spec.json',spec)
            receipt=base.bank.shared.bounded.run_logged([sys.executable,'-Bu',__file__,str(path),'worker',str(dest)],
                                            dest/'worker',lane,timeout=1200)
            if receipt['returncode']:raise RuntimeError(spec['id']+' '+(dest/'worker/stderr.txt').read_text()[-1000:])
            return dict(ok=True,row=read(dest/'audited.json'))
        def close(row):
            with (out/'closed.jsonl').open('a') as f:print(json.dumps(row),file=f)
        finished=base.bank.shared.schedule(specs,lanes,work,close)
        if any(not x['ok'] for x in finished) or len(finished)!=72:
            save(out/'failure.json',dict(closed=len(finished),errors=[x for x in finished if not x['ok']]))
            raise RuntimeError('preserved incomplete or invalid panel')
        save(out/'result.json',analyze(p,[x['row'] for x in finished]))


HERE=Path(__file__).parent
if __name__=='__main__':
    path=Path(sys.argv[1]).resolve();p=read(path)
    if len(sys.argv)>2:worker(p,Path(sys.argv[3]))
    else:main(p,path)
