"""Independent replay/private-history/clock audit, after moves are committed."""
from collections import Counter
import math


def audit(replay, metrics, spec, plan):
    import chess
    from referee import FowBoard, fow_moves, observation, outcome, position_key
    from benchmarks.public_policy.private_stream import Stream
    from benchmarks.public_prior.inference import move_key
    frames=replay['frames'];plies=len(frames)-1
    assert replay['result'] in ('1-0','0-1','1/2-1/2')
    assert not replay.get('failedSide'), 'Forfeit recorded'
    assert not replay.get('warnings'), 'Protocol warning'
    assert replay['reason']!='Move limit reached'
    assert replay['timeControl']==dict(baseSeconds=plan['baseSeconds'],incrementSeconds=plan['incrementSeconds'])
    board=FowBoard();boards=[board.copy()]
    for frame in frames[1:]:
        move=chess.Move.from_uci(frame['move']);assert move in fow_moves(board)
        board.push(move);boards.append(board.copy())
    for ply,(frame,board) in enumerate(zip(frames,boards)):
        assert frame['ply']==ply
        assert frame['board']==''.join(board.piece_at(q).symbol() if board.piece_at(q) else '-' for q in range(64))
        assert frame['white']==observation(board,True) and frame['black']==observation(board,False)
    if replay['reason']!='Synthetic audit fixture':
        assert outcome(boards[-1],Counter(position_key(b) for b in boards))==(replay['result'],replay['reason'])
    report={}
    for side in (True,False):
        color='white' if side else 'black';index=0 if side else 1
        rows=metrics[color];turns=list(range(index,plies,2));assert len(rows)==len(turns)
        candidate=side==spec['white'];new=candidate or spec['opponent']=='uniform'
        stream=Stream(color);previous=-1;features=None;sources=Counter();errors=Counter()
        empty=active=proposed=0;maximum_gap=maximum_pre=0.
        for row,ply in zip(rows,turns):
            frame=frames[ply];after=frames[ply+1];clock=frame['clocks'][index]
            assert row['ply']==ply and row['move']==after['move']
            assert row['move'] in {m.uci() for m in fow_moves(boards[ply])}
            # Referee prompts retain nine decimal places; saved frames retain
            # six. Reconstruct features from the actual independently bounded
            # wire clock, not from the coarser replay value.
            assert abs(row['inputClockSeconds']-clock)<=.000000501
            charged=clock+plan['incrementSeconds']-after['clocks'][index]
            assert charged>=0 and after['clocks'][index]>0
            assert math.isclose(frame['clocks'][1-index],after['clocks'][1-index],abs_tol=2e-6)
            allowance=min(max(0.,clock-min(.25,.10*clock)),min(5.,.8*plan['incrementSeconds']+max(0.,clock-10.)/50.))
            assert math.isclose(row['budgetSeconds'],allowance,abs_tol=2e-6)
            assert row['decisionSeconds']<=allowance+plan['maxOvershootSeconds']
            gap=charged-row['decisionSeconds'];assert -.02<=gap<=plan['maxTransportGapSeconds']
            maximum_gap=max(maximum_gap,abs(gap));sources[row['source']]+=1;empty+=row['currentWorlds']==0
            assert row['uci']['hardKills']==row['uci']['restarts']==0
            if row['error']:
                errors[row['error']]+=1
                assert not row['error'].startswith('search integrity:'),row['error']
            if not new:continue
            assert row['wireVersion']=='public-prior-v1'
            expected=[observation(boards[t],side) for t in range(previous+1,ply+1)]
            assert row['privateInputs']==expected
            for view in expected:
                current=stream.observe(view,row['inputClockSeconds'])
                if current is not None:features=current
            previous=ply;info=row['publicPrior']
            assert features==info['features'],'Private features differ from replayed own history'
            stream.record(row['move'])
            assert info['mode']==('learned' if candidate else 'uniform') and info['mixture']==.25
            assert info['fullSupport'] and not info['objectiveChanged'] and not info['finalCommitChanged']
            probabilities=info['probabilities'];assert set(probabilities)==set(features['legal'])
            assert all(math.isfinite(p) and p>0 for p in probabilities.values())
            assert math.isclose(sum(probabilities.values()),1.,abs_tol=1e-6)
            if not candidate:assert max(probabilities.values())==min(probabilities.values())
            assert 0<=info['inferenceSeconds']<=info['preludeSeconds']<allowance
            assert math.isclose(row['parentBudgetSeconds']+info['preludeSeconds'],allowance,abs_tol=2e-6)
            assert row['decisionSeconds']>=row['parentDecisionSeconds']+info['preludeSeconds']
            assert sum(info['rootActionCounts'].values())==info['proposed']<=info['calls']
            assert set(info['rootActionCounts'])<={str(move_key(m)) for m in features['legal']}
            assert 0<=info['emptyProposals']<=info['proposed']
            maximum_pre=max(maximum_pre,info['preludeSeconds']);active+=info['proposed']>0;proposed+=info['proposed']
        report[color]=dict(decisions=len(rows),sources=dict(sources),emptyBeliefDecisions=empty,
            errors=dict(errors),activePriorDecisions=active,proposals=proposed,
            maxTransportGapSeconds=maximum_gap,maxPreludeSeconds=maximum_pre)
    return dict(passed=True,privateInputsChecked=True,legalMovesChecked=True,clocksChecked=True,
                noForfeits=True,decisionAudit=report,refereeTruthUsedOnlyAfterDecisions=True)


def contracts():
    import copy
    from referee import FowBoard,fow_moves,observation,make_frame
    from benchmarks.public_policy.private_stream import Stream
    board=FowBoard();boards=[board.copy()];frames=[make_frame(board,[180.,180.])]
    rows={'white':[],'black':[]};streams={c:Stream(c) for c in rows};last={c:-1 for c in rows}
    for ply in range(4):
        side=board.turn;color='white' if side else 'black';index=0 if side else 1
        clock=frames[-1]['clocks'][index];views=[observation(boards[t],side) for t in range(last[color]+1,ply+1)]
        feature=None
        for v in views:
            f=streams[color].observe(v,clock)
            if f:feature=f
        last[color]=ply;move=feature['legal'][0];streams[color].record(move)
        allowance=min(5.,1.6+max(0.,clock-10.)/50.)
        rows[color].append(dict(ply=ply,move=move,inputClockSeconds=clock,privateInputs=views,
            wireVersion='public-prior-v1',source='search',currentWorlds=1,budgetSeconds=allowance,
            decisionSeconds=.5,parentBudgetSeconds=allowance-.01,parentDecisionSeconds=.48,error=None,
            uci=dict(hardKills=0,restarts=0),publicPrior=dict(mode='learned' if side else 'uniform',
                mixture=.25,features=feature,probabilities={m:1/len(feature['legal']) for m in feature['legal']},
                preludeSeconds=.01,inferenceSeconds=.001,calls=0,proposed=0,emptyProposals=0,rootActionCounts={},
                fullSupport=True,objectiveChanged=False,finalCommitChanged=False)))
        clocks=list(frames[-1]['clocks']);clocks[index]+=1.5
        board.push_uci(move);boards.append(board.copy());frames.append(make_frame(board,clocks,move))
    replay=dict(frames=frames,result='1/2-1/2',reason='Synthetic audit fixture',timeControl=dict(baseSeconds=180.,incrementSeconds=2.))
    spec=dict(white=True,opponent='uniform');plan=dict(baseSeconds=180.,incrementSeconds=2.,maxOvershootSeconds=.15,maxTransportGapSeconds=2.)
    assert audit(replay,rows,spec,plan)['passed'];rejected=0
    rounded=copy.deepcopy(rows)
    rounded['white'][1]['inputClockSeconds']+=.000000249
    rounded['white'][1]['publicPrior']['features']['clock']+=.000000249
    assert audit(replay,rounded,spec,plan)['passed']
    for kind in ('private','clock','legal','mode','probability','feature','budget','failure'):
        rr=copy.deepcopy(replay);mm=copy.deepcopy(rows);row=mm['white'][0]
        if kind=='private':row['privateInputs'][0]='?'*64
        elif kind=='clock':row['inputClockSeconds']-=1
        elif kind=='legal':row['move']='e1e8'
        elif kind=='mode':row['publicPrior']['mode']='uniform'
        elif kind=='probability':row['publicPrior']['probabilities'][row['move']]=0.
        elif kind=='feature':row['publicPrior']['features']['view']='?'*64
        elif kind=='budget':row['parentBudgetSeconds']+=1
        else:rr['failedSide']='black'
        try:audit(rr,mm,spec,plan)
        except AssertionError:rejected+=1
        else:raise AssertionError('Corruption accepted: '+kind)
    return dict(passed=True,negativeControls=rejected,wireReplayRounding=True,syntheticOnly=True)
