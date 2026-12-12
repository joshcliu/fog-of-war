"""Replay sealed Rust witnesses from the initial board, independently score every rollout."""
from collections import Counter
import json
from pathlib import Path
import random
import sys
from statistics import median

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
import numpy as np
from referee import FowBoard, fow_moves, observation, outcome, position_key
from uniform_random import ObservationTracker
from research.full_menu_player import Player, private_view, move_features
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,sha


def context(path,case,fen):
    b=FowBoard()
    white=case['side']=='white'
    views=[[],[]]; history=[]
    reps=Counter()
    for i in range(len(path)+1):
        for side in (False,True):views[side].append(observation(b,side))
        if views[white][-1]!=case['observations'][i]:return None,'inconsistent private observation'
        reps[position_key(b)]+=1
        if outcome(b,reps):return None,'past terminal prefix'
        if i==len(path):break
        c=path[i]; m=chess.Move(c%64,c//64%64,c//4096 or None)
        if m not in fow_moves(b): return None,'referee-illegal historical move'
        if b.turn==white:assert case['ownMoves'][str(i)]==m.uci()
        b.push(m);history.append(m)
    compared=FowBoard(fen)
    assert b.fen(en_passant='fen')==compared.fen(en_passant='fen')
    return (history,b,reps,views),None


def replay_return(init, action, draws, player):
    history,original,reps,views=init
    b=original.copy(stack=False);reps=reps.copy()
    trackers=[ObservationTracker(side) for side in [False,True]]
    memory=[np.zeros(64,dtype=np.uint8) for side in trackers]
    current=[None,None]
    def see(black,white):
        for side,text in enumerate((black,white)):
            trackers[side].observe(text)
            current[side]=private_view(text,bool(side))
            np.copyto(memory[side],current[side],where=current[side]!=0)
    for i in range(len(history)+1):
        see(views[0][i],views[1][i])
        if i<len(history):trackers[i%2==0].record_move(history[i])
    start=b.turn;ply=len(history)
    for step in range(4):
        side=b.turn
        legal=sorted(trackers[side].legal_moves(),key=lambda x:x.uci())
        assert set(legal)==set(fow_moves(b))
        if step==0:m=chess.Move.from_uci(action)
        else:
            st=player.states(current[side],memory[side],True,ply)[0]
            indices=np.array([[m.from_square,m.to_square] for m in legal])^(0 if side else 56)
            keys=move_features(current[side],indices[:,0],indices[:,1],np.array([m.promotion-1 if m.promotion else 0 for m in legal]))
            logits=player.policy(st,keys).astype(float)
            cdf=np.cumsum(np.exp(logits-logits.max()))
            m=legal[min(len(legal)-1,np.searchsorted(cdf/cdf[-1],draws[step-1]))]
        assert m in legal
        trackers[side].record_move(m);b.push(m);ply+=1
        reps[position_key(b)]+=1
        result=outcome(b,reps)
        if result:
            value=.5 if result[0]=='1/2-1/2' else float((result[0]=='1-0')==start)
            return value, result[1], step+1
        see(observation(b,False),observation(b,True))
    estimates=[]
    for side in (False,True):
        v=player.values(player.states(current[side],memory[side],b.turn==side,ply))[0]
        estimates.append(.5*(1+float(v)*(1 if side==start else -1)))
    return sum(estimates)/2,None,4


def audit(plan):
    folder=ROOT/plan['output']; rows=[];counts=Counter();times=[];ratios=[]
    host=read(folder/'review.json');model=Player(ROOT/plan['player'])
    for n,h in {**plan['hashes'],**plan['remoteHashes']}.items():assert sha(ROOT/n)==h,n
    assert read(folder/'protocol.json') == plan
    exits = read(folder/'exits.json')
    failed = {int(i): codes for i, codes in exits.items() if any(codes.values())}
    assert set(map(int, exits)) == set(range(len(plan['cases'])))
    assert {r['case'] for r in host['rows']} == set(range(len(plan['cases']))) - failed.keys()
    assert len(failed) == host['failures']
    for i,name in enumerate(plan['cases']):
        if i in failed:
            for arm, code in failed[i].items():
                if code:
                    assert 'AssertionError' in (folder/f'{i:02}-{arm}.log').read_text()
            continue
        base,tracked=[read(folder/f'{i:02}-{a}.json') for a in ('base','tracked')]
        assert base['milestones']==tracked['milestones'] and base['fens']==tracked['fens']
        case=read(ROOT/name);counts['cases']+=1
        timely=[];all_deltas=[];reasons=Counter()
        for j,(fen,path,r) in enumerate(zip(tracked['fens'],tracked['paths'],tracked['paired'],strict=True)):
            counts['drawn']+=1
            local,reason=context(path,case,fen) if path is not None else (None,'untracked')
            assert reason==r['reason']
            if reason:
                reasons[reason]+=1
                assert r['pair'] is None
                continue
            counts['live']+=1
            rng=random.Random(plan['rolloutSeed']+1000*i+j);draws=[rng.random() for _ in range(3)]
            for a,rec in zip(case['choices'],r['pair'],strict=True):
                v,why,n=replay_return(local,a,draws,model)
                assert abs(v-rec['value'])<1e-6 and why==rec['terminal'] and n==rec['steps']
                counts['rollouts']+=1
                if why: counts['terminated']+=1
            d=r['pair'][1]['value']-r['pair'][0]['value'];all_deltas.append(d)
            if r['elapsed']<=plan['querySeconds']:timely.append(d)
        n=len(tracked['fens']);lb=(sum(timely)-(n-len(timely)))/n if n else -1
        select=len(timely)>=max(4,(3*n+3)//4) and lb>plan['minimumAdvantage']
        assert int(select)==tracked['selection'] and len(timely)==tracked['timelyPairs'] and abs(lb-tracked['missingMassLower'])<1e-8
        counts['timely']+=len(timely);counts['alternate']+=select
        vals=tracked['paired']
        if vals:times.append(vals[-1]['elapsed'])
        ratios.append(tracked['seconds']/base['seconds'])
        rows.append(dict(case=i,ply=len(case['observations'])-1,drawn=n,valid=len(all_deltas),timely=len(timely),rejected=reasons,alternate=select,
                         allPairDelta=sum(all_deltas)/len(all_deltas) if all_deltas else None,
                         lateCompleteSeconds=vals[-1]['elapsed'] if vals else None,observedWorlds=base['worlds'],
                         archivedWorlds=base['archivedWorlds'],linked=tracked['witnessStats'],rssKiB=tracked['peakRssKiB']))
    own=dict(parity=not failed,cost=median(ratios)<=1.25,memory=not failed and all(r['rssKiB']<2*1024**2 and r['linked'][1]<=plan['maxLinks'] for r in rows),
             timely=sum(r['timely']>=24 for r in rows)>=7,distinctChoices=counts['alternate']>=2)
    assert own==host['gates'] and all(own.values())==host['qualified']
    return dict(failedCases=failed,counts=counts,guard=own,qualified=all(own.values()),cases=rows,
                medianUpdateTimeRatio=median(ratios),medianAllPairsSeconds=median(times) if times else None,
                protocolSha256=sha(folder/'protocol.json'),hostReviewSha256=sha(folder/'review.json'),
                strengthGames=0)

if __name__=='__main__':
    with compute_slot('independently verify survival witness study'):
        result=audit(read(Path(sys.argv[1])))
        with Path(sys.argv[2]).open('x') as f:json.dump(result,f,indent=2,allow_nan=False);f.write('\n')
        print(result['counts'],result['guard'])
