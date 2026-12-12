"""Grouped private-transcript fixtures and exact offline teacher supervision."""
from collections import Counter,defaultdict
from datetime import datetime
import hashlib,random,re
from pathlib import Path
import numpy as np
import chess
from benchmarks.history_particles.study import read,save,sha
from benchmarks.history_particles.review import FowBoard,fow_moves,observation,position_key,outcome
from research.history_particles import Query,fen
from research.history_particles_native import NativeRules,NativeHistorySampler
from research.history_bridge import BridgePotential
from research.history_bridge_surrogate import context,hypothesis


def parse_timestamp(value):
    """Accept arena nanoseconds on Python 3.10; grouping needs microseconds.

    Older fromisoformat accepts only three or six fractional digits. Preserve
    timezone offsets and truncate, rather than round across a second boundary.
    """
    normalized=re.sub(r'(\d{2}:\d{2}:\d{2})\.(\d+)',
        lambda m:m.group(1)+'.'+(m.group(2)+'000000')[:6],value)
    return datetime.fromisoformat(normalized.replace('Z','+00:00')).timestamp()


def select(root,plan):
    manifest=read(root/plan['cache']/'manifest.json');cacheplan=read(root/plan['cache']/'plan.json')
    teams={t['id'] for t in cacheplan['teams']};assert len(teams)==20 and manifest['bothTop20']
    parent={g['id']:g['id'] for g in manifest['games']};raws={};seen={};pairs=defaultdict(list)
    def find(x):
        while parent[x]!=x:parent[x]=parent[parent[x]];x=parent[x]
        return x
    def join(a,b):
        a,b=find(a),find(b)
        if a!=b:parent[max(a,b)]=min(a,b)
    for g in manifest['games']:
        assert sha(root/g['path'])==g['sha256'];raw=read(root/g['path']);identity=raw['id']
        assert identity==g['id'] and all(raw[s+'PlayerId'] in teams for s in ('white','black'))
        moves=tuple(f['move'] for f in raw['frames'][1:])
        for key in [('full',moves)]+([('prefix24',moves[:24])] if len(moves)>=24 else []):
            if key in seen:join(identity,seen[key])
            else:seen[key]=identity
        pair=tuple(sorted((raw[s+'PlayerId'],raw[s+'Version']) for s in ('white','black')))
        pairs[pair].append((parse_timestamp(raw['createdAt']),identity))
        raws[identity]=(g,raw,moves,pair)
    for values in pairs.values():
        values.sort()
        for (a,i),(b,j) in zip(values,values[1:]):
            if b-a<=1800:join(i,j)
    consumed={g['id'] for g in read(root/plan['consumedSelection'])['selected']}
    blocked={find(i) for i in consumed};groups=defaultdict(list)
    for i,(_,_,moves,_) in raws.items():
        if len(moves)>=50 and find(i) not in blocked:groups[find(i)].append(i)
    rank=lambda x:hashlib.sha256(f"{plan['selectionSeed']}:{x}".encode()).hexdigest()
    chosen=[];pair_count=Counter();need=sum(plan['splitGames'].values())
    for family in sorted(groups,key=rank):
        identity=min(groups[family],key=rank);g,raw,_,pair=raws[identity]
        if pair_count[pair]>=8:continue
        pair_count[pair]+=1
        chosen.append(dict(id=identity,path=g['path'],sha256=g['sha256'],family=family,pair=pair))
        if len(chosen)==need:break
    assert len(chosen)==need,{'eligibleFamilies':len(groups),'selected':len(chosen),'needed':need}
    cursor=0
    for split,count in plan['splitGames'].items():
        for g in chosen[cursor:cursor+count]:g['split']=split
        cursor+=count
    assert len({g['family'] for g in chosen})==need
    return dict(selected=chosen,hashesChecked=len(raws),bothTop20=True,eligibleFamilies=len(groups),
        excludedConsumedFamilies=len(blocked),familyGrouping='full/prefix24 overlap +30min adjacent versioned matchup',
        outcomesUsed=False,splitGames=plan['splitGames'],matchups=len(pair_count),
        scope='Grouped holdout for this new surrogate; no universal never-inspected archive claim.')


def private_query(raw,side,end=48):
    return dict(side='white' if side else 'black',observations=[f['white' if side else 'black'] for f in raw['frames'][:end+1]],
        ownMoves={str(f['ply']):f['move'] for f in raw['frames'][1:end+1] if (f['ply']%2==1)==side},liveEndpoint=True)


def collect(job):
    root=Path(job['root']);out=root/job['output'];out.mkdir(exist_ok=False)
    game=job['game'];assert sha(root/game['path'])==game['sha256'];raw=read(root/game['path'])
    rng=random.Random(job['seed']);library=root/job['library'];rules=NativeRules(library)
    boards=[];keys=[];b=FowBoard();chain=(position_key(b),)
    for depth,frame in enumerate(raw['frames'][:49]):
        assert frame['ply']==depth and not outcome(b,Counter(chain))
        if depth:
            move=chess.Move.from_uci(frame['move']);assert move in fow_moves(b)
            b.push(move);chain=chain+(position_key(b),)
        assert frame['white']==observation(b,True) and frame['black']==observation(b,False)
        boards.append(fen(b));keys.append(chain)
    contexts=[];context_index={};rows=[];codes=[];metadata=[];labels=[];indices=[];teacherChecks=0
    for side in (True,False):
        record=private_query(raw,side);query=Query.from_private(record);teacher=BridgePotential(query,library)
        save(out/('white.json' if side else 'black.json'),record)
        for depth in range(4,47):
            if (boards[depth].split()[1]=='w')==side:continue
            follow=query.private_record()['ownMoves'].get(str(depth+2),'')
            facts,children=rules.expand(boards[depth],follow);choices=[]
            for action,edge in children.items():
                ck=keys[depth]+(edge.child.key,)
                if edge.child.view(side)!=query.observations[depth+1] or NativeHistorySampler._terminal(edge.child,ck):continue
                if follow:
                    fk=ck+(edge.follow.key,)
                    if not edge.has_follow or edge.follow.view(side)!=query.observations[depth+2] or NativeHistorySampler._terminal(edge.follow,fk):continue
                choices.append(action)
            actual=raw['frames'][depth+1]['move'];assert actual in choices
            other=sorted(a for a in choices if a!=actual);rng.shuffle(other);chosen=[actual]+other[:7]
            for action in chosen:
                edge=children[action];ck=keys[depth]+(edge.child.key,)
                states=[(edge.child.fen.decode(),ck,depth+1,False)]
                if follow and depth+2<48:states.append((edge.follow.fen.decode(),ck+(edge.follow.key,),depth+2,True))
                for current,history,d,own_follow in states:
                    key=(side,d)
                    if key not in context_index:
                        context_index[key]=len(contexts);contexts.append(context(query,d))
                    value=teacher.value(current,history,d)
                    code,meta=hypothesis(current,side,d,48,Counter(history)[history[-1]])
                    rows.append(dict(side=side,basePly=depth,action=action,ownFollow=own_follow,depth=d,fen=current,
                        context=context_index[key],potential=value,actualPrefix=action==actual))
                    codes.append(code);metadata.append(meta);indices.append(context_index[key]);labels.append(np.log(value))
                    # A fixed systematic subset checks the teacher against a
                    # separate pure-Python enumerator; never inspect outcomes.
                    if len(rows)%97==1:
                        from benchmarks.history_particles.bridge_review import PythonBridge
                        checked=PythonBridge(record).value(FowBoard(current),Counter(history),d)
                        assert abs(checked-value)<1e-12;teacherChecks+=1
    assert rows
    np.savez_compressed(out/'arrays.npz',contexts=np.stack(contexts).astype(np.uint8),boards=np.stack(codes).astype(np.uint8),
        metadata=np.stack(metadata),indices=np.array(indices,dtype=np.int32),labels=np.array(labels,dtype=np.float32))
    save(out/'rows.json',rows)
    result=dict(game=game,rows=len(rows),contexts=len(contexts),teacherChecks=teacherChecks,
        labelMinimum=min(labels),labelMaximum=max(labels),output=job['output'],passed=True,
        sourceSha256=game['sha256'],arraysSha256=sha(out/'arrays.npz'),rowsSha256=sha(out/'rows.json'))
    save(out/'summary.json',result);return result
