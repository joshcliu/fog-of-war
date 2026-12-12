"""Passive full-game audit; referee boards never enter bot decisions."""
from collections import Counter
import math


def audit(replay,metrics,spec,plan):
    import chess
    from referee import FowBoard,fow_moves,observation
    frames=replay['frames'];plies=len(frames)-1
    assert replay['result'] in ('1-0','0-1','1/2-1/2'), 'Incomplete game'
    assert not replay.get('failedSide'), 'Forfeit recorded; stop new admissions'
    assert replay['reason']!='Move limit reached','Length guard is not a natural draw'
    assert replay['timeControl']==dict(baseSeconds=plan['baseSeconds'],incrementSeconds=plan['incrementSeconds'])
    assert not replay.get('warnings'),'Protocol/log warning'
    # The official replay carries board strings and observations, not FENs.
    # Reconstruct rights/EP/counters from the actual legal move sequence.
    board=FowBoard();boards=[board.copy()]
    for frame in frames[1:]:
        move=chess.Move.from_uci(frame['move'])
        assert move in fow_moves(board), 'Replay contains illegal transition'
        board.push(move);boards.append(board.copy())
    for ply,(frame,board) in enumerate(zip(frames,boards)):
        assert frame['ply']==ply
        assert frame['board']==''.join(board.piece_at(q).symbol() if board.piece_at(q) else '-' for q in range(64))
        assert frame['white']==observation(board,True) and frame['black']==observation(board,False)
    if replay['reason']!='Synthetic audit fixture':
        from referee import position_key,outcome
        terminal=outcome(boards[-1],Counter(position_key(b) for b in boards))
        assert terminal==(replay['result'],replay['reason']), 'Result is not the reconstructed terminal outcome'
    results={}
    for side in (True,False):
        color='white' if side else 'black';index=0 if side else 1
        rows=metrics[color];turns=list(range(index,plies,2))
        assert len(rows)==len(turns), 'Missing or extra accepted-move telemetry'
        candidate=side==spec['white'];new_arch=candidate or spec['opponent']=='random'
        sources=Counter();empty=0;reused=expanded=0;max_transfer=0.;max_phase=0.;max_charge_gap=0.
        previous_ply=None
        for row,ply in zip(rows,turns):
            frame=frames[ply];after=frames[ply+1]
            board=boards[ply];legal={m.uci() for m in fow_moves(board)}
            assert board.turn==side and row['ply']==ply and row['move']==after['move']
            assert row['move'] in legal
            clock=frame['clocks'][index]
            assert math.isclose(row['inputClockSeconds'],clock,abs_tol=2e-6)
            charged=clock+plan['incrementSeconds']-after['clocks'][index]
            assert charged>=0 and after['clocks'][index]>0
            assert math.isclose(frame['clocks'][1-index],after['clocks'][1-index],abs_tol=2e-6)
            sources[row['source']]+=1;empty+=row['currentWorlds']==0
            if not new_arch:continue
            assert row['wireVersion']=='discovery-v1' and row['directed']==candidate
            assert row['retainsAcrossTurns'] is False and row['usesOldCommitGuards'] is False
            first=0 if previous_ply is None else previous_ply+1
            expected=[observation(boards[t],side) for t in range(first,ply+1)]
            assert row['privateInputs']==expected,'Private protocol history mismatch'
            previous_ply=ply
            allowance=min(max(0.,clock-min(.25,.1*clock)),min(5.,.8*plan['incrementSeconds']+max(0.,clock-10.)/50.))
            assert math.isclose(row['budgetSeconds'],allowance,abs_tol=2e-6)
            assert row['seconds']<=allowance+plan['maxOvershootSeconds']
            assert row['uci']['hardKills']==row['uci']['restarts']==0
            gap=charged-row['seconds'];max_charge_gap=max(max_charge_gap,abs(gap))
            # Transport/logging and host scheduling are visible, not equated
            # with internal computation. Gross divergence is an audit failure.
            assert -.02<=gap<=plan['maxTransportGapSeconds']
            search=row['search']
            if row['source']=='emergency':
                assert row['error'] or not row['currentWorlds']
                continue
            assert row['source'] in ('discovery-initial','discovery-refined')
            from benchmarks.continual_search.review_discovery_clock import check_phase
            feature=dict(side=color,observations=[observation(board,side)])
            assert row['initialSearch'] and not row['initialSearch']['carriedNodes']
            for phase in ('initialSearch','refinedSearch'):
                if row[phase]:check_phase(row[phase],feature)
            assert search==(row['refinedSearch'] or row['initialSearch'])
            assert len(row['addedFens'])<=8
            if row['refinedSearch']:
                assert search['optimizerReset'] and search['retainedPhysicalWorlds']==row['initialSearch']['currentRoots']
            assert search['nativeBoundary'] and search['mixedResolveMaxmargin']
            assert search['nodes']<=plan['nodeCap'] and search['minGlobalEntryMass']>0
            policy=search['policy'];assert set(policy)==legal
            assert all(math.isfinite(p) and p>=0 for p in policy.values())
            assert math.isclose(sum(policy.values()),1.,abs_tol=1e-10)
            assert row['move']==min(policy,key=lambda m:(-policy[m],m))
            reused+=search['coldReason'] is None
            expanded+=search['carriedExpanded']>0
            max_transfer=max(max_transfer,search['transferSeconds']);max_phase=max(max_phase,search['conditionSeconds'])
        results[color]=dict(decisions=len(rows),sources=dict(sources),emptyBeliefDecisions=empty,
            historyReuseDecisions=reused,expandedReuseDecisions=expanded,
            maxTransferSeconds=max_transfer,maxConditionSeconds=max_phase,maxTransportGapSeconds=max_charge_gap)
    return dict(passed=True,privateInputsChecked=True,legalMovesChecked=True,clocksChecked=True,
                noForfeits=True,decisionAudit=results,refereeTruthUsedOnlyAfterDecisions=True)


def contracts():
    """Auditor must reject independent legal, private-history and clock corruptions."""
    import copy
    from referee import FowBoard,fow_moves,observation,make_frame
    board=FowBoard();boards=[board.copy()];frames=[make_frame(board,[180.,180.])];rows={'white':[],'black':[]}
    for ply in range(4):
        side=board.turn;index=0 if side else 1;color='white' if side else 'black'
        legal=sorted(m.uci() for m in fow_moves(board));move=legal[0]
        clock=frames[-1]['clocks'][index]
        observations=[observation(boards[t],side) for t in range(max(0,ply-1),ply+1)]
        row=dict(ply=ply,move=move,inputClockSeconds=clock,privateInputs=observations,
            directed=side,wireVersion='discovery-v1',source='discovery-initial',currentWorlds=1,
            retainsAcrossTurns=False,usesOldCommitGuards=False,addedFens=[],refinedSearch={},
            budgetSeconds=min(5.,1.6+max(0.,clock-10.)/50.),seconds=.5,uci=dict(hardKills=0,restarts=0),
            search=dict(nativeBoundary=True,mixedResolveMaxmargin=True,nodes=21,minGlobalEntryMass=1.,
                policy={m:1/len(legal) for m in legal},carriedNodes=0,coldReason='no-previous-search' if side else 'disabled',
                carriedExpanded=0,transferSeconds=0.,conditionSeconds=0.))
        search=row['search'];search.update(currentRoots=1,iterations=8,value=0.)
        policy=search['policy'];values={m:0. for m in legal}
        search['publishedAnalysis']=dict(iteration=8,policy=policy,selected=move,value=0.,rootMass=1.,pMax=1.,
            actionValues=values,roots=[dict(root=0,fen=board.fen(),weight=1.,actionValues=values)],
            groups=[dict(roots=[0],chance=[1.],alpha=1.,follow=1.,maxmargin=1.,entry=1.)])
        row['initialSearch']=copy.deepcopy(search)
        rows[color].append(row);clocks=list(frames[-1]['clocks']);clocks[index]+=1.5
        board.push_uci(move);boards.append(board.copy());frames.append(make_frame(board,clocks,move))
    replay=dict(frames=frames,result='1/2-1/2',reason='Synthetic audit fixture',timeControl=dict(baseSeconds=180.,incrementSeconds=2.))
    spec=dict(white=True,opponent='random');plan=dict(baseSeconds=180.,incrementSeconds=2.,maxOvershootSeconds=.15,maxTransportGapSeconds=2.,nodeCap=32768)
    assert audit(replay,rows,spec,plan)['passed']
    rejected=0
    for kind in ('private','legal','clock','policy','mode','failure','value','root','reuse'):
        rr=copy.deepcopy(replay);mm=copy.deepcopy(rows)
        if kind=='private':mm['black'][0]['privateInputs'][0]='?'*64
        elif kind=='legal':mm['white'][0]['move']='e1e8';rr['frames'][1]['move']='e1e8'
        elif kind=='clock':mm['white'][0]['inputClockSeconds']-=5
        elif kind=='policy':mm['black'][0]['search']['policy'][mm['black'][0]['move']]=0.
        elif kind=='mode':mm['black'][0]['directed']=True
        elif kind=='value':mm['white'][0]['initialSearch']['publishedAnalysis']['actionValues'][mm['white'][0]['move']]=.5
        elif kind=='root':mm['white'][0]['initialSearch']['publishedAnalysis']['roots'][0]['fen']=boards[-1].fen()
        elif kind=='reuse':mm['white'][0]['initialSearch']['carriedNodes']=1
        else:rr['failedSide']='white'
        try:audit(rr,mm,spec,plan)
        except AssertionError:rejected+=1
        else:raise AssertionError('Corruption not detected: '+kind)
    return dict(passed=True,negativeControls=rejected,syntheticOnly=True)
