"""Post-decision rules, private input, source, clocks and atomic guard audit."""
from collections import Counter
import math


def audit(replay, metrics, spec, plan):
    import chess
    from referee import FowBoard, fow_moves, observation, outcome, position_key
    frames = replay['frames']; plies = len(frames)-1
    assert replay['result'] in ('1-0', '0-1', '1/2-1/2')
    assert not replay.get('failedSide') and not replay.get('warnings')
    assert replay['reason'] != 'Move limit reached'
    assert replay['timeControl'] == dict(baseSeconds=plan['baseSeconds'], incrementSeconds=plan['incrementSeconds'])
    board = FowBoard(); boards = [board.copy()]
    for frame in frames[1:]:
        move = chess.Move.from_uci(frame['move']); assert move in fow_moves(board)
        board.push(move); boards.append(board.copy())
    for ply, (frame, board) in enumerate(zip(frames, boards)):
        assert frame['ply'] == ply
        assert frame['board'] == ''.join(board.piece_at(q).symbol() if board.piece_at(q) else '-' for q in range(64))
        assert frame['white'] == observation(board, True) and frame['black'] == observation(board, False)
    if replay['reason'] != 'Synthetic audit fixture':
        assert outcome(boards[-1], Counter(position_key(b) for b in boards)) == (replay['result'], replay['reason'])
    reports = {}
    for side in (True, False):
        color = 'white' if side else 'black'; index = int(not side)
        rows = metrics[color]; turns = list(range(index, plies, 2))
        assert len(rows) == len(turns)
        candidate = side == spec['white']; previous = -1
        empty = completed = changed = incomplete = 0
        maximum_gap = 0.; sources = Counter(); errors = Counter()
        for row, ply in zip(rows, turns):
            frame, after = frames[ply:ply+2]; clock = frame['clocks'][index]
            assert row['ply'] == ply and row['move'] == after['move']
            assert row['move'] in {m.uci() for m in fow_moves(boards[ply])}
            assert abs(row['inputClockSeconds']-clock) <= .000000501
            charged = clock+plan['incrementSeconds']-after['clocks'][index]
            assert charged >= 0 and after['clocks'][index] > 0
            assert math.isclose(frame['clocks'][1-index], after['clocks'][1-index], abs_tol=2e-6)
            allowance = min(max(0., clock-min(.25,.10*clock)), min(5.,.8*plan['incrementSeconds']+max(0.,clock-10.)/50.))
            assert math.isclose(row['budgetSeconds'], allowance, abs_tol=2e-6)
            assert row['decisionSeconds'] <= allowance+plan['maxOvershootSeconds']
            gap = charged-row['decisionSeconds']; assert -.02 <= gap <= plan['maxTransportGapSeconds']
            maximum_gap = max(maximum_gap, abs(gap))
            sources[row['source']] += 1; empty += row['currentWorlds'] == 0
            assert row['uci']['hardKills'] == row['uci']['restarts'] == 0
            if row['error']:
                errors[row['error']] += 1
                assert not row['error'].startswith('search integrity:')
            assert row['guardIncomplete'] == any(not g['completed'] for g in row['guards'])
            for guard in row['guards']:
                assert guard['name'] in ('_commit_material_check', '_catastrophe_prune')
                if not guard['completed']:
                    incomplete += 1
                    assert guard['input'] == guard['output']
                if guard['name'] == '_catastrophe_prune':
                    completed += guard['completed']
                    changed += guard['input'] != guard['output']
            if candidate:
                assert row['wireVersion'] == 'monotonic-guard-v1'
                assert row['privateInputs'] == [observation(boards[t], side) for t in range(previous+1, ply+1)]
                info = row['monotonicMaterialGuard']
                assert info['enabled'] and not any(info[k] for k in ('searchChanged','timingChanged','beliefChanged'))
                assert info['rule'] == 'replacement king fraction <= input on the same evaluated sample'
                previous = ply
        reports[color] = dict(decisions=len(rows), sources=dict(sources), errors=dict(errors),
            emptyBeliefDecisions=empty, completedPrunes=completed, changedPrunes=changed,
            incompleteGuards=incomplete, maxTransportGapSeconds=maximum_gap)
    return dict(passed=True, privateInputsChecked=True, legalMovesChecked=True, clocksChecked=True,
        noForfeits=True, decisionAudit=reports, refereeTruthUsedOnlyAfterDecisions=True)


def contracts():
    import copy
    from referee import FowBoard, fow_moves, observation, make_frame
    board = FowBoard(); boards = [board.copy()]; frames = [make_frame(board,[180.,180.])]
    rows = {'white':[], 'black':[]}; previous = {'white':-1,'black':-1}
    for ply in range(4):
        side = board.turn; color = 'white' if side else 'black'; index = int(not side)
        move = sorted(m.uci() for m in fow_moves(board))[0]; clock = frames[-1]['clocks'][index]
        row = dict(ply=ply, move=move, inputClockSeconds=clock, source='search', currentWorlds=1,
            budgetSeconds=min(5.,1.6+max(0.,clock-10.)/50.), decisionSeconds=.5, error=None,
            uci=dict(hardKills=0,restarts=0), guards=[dict(name='_catastrophe_prune',completed=False,input=move,output=move)],guardIncomplete=True)
        if side:
            row.update(privateInputs=[observation(boards[t],side) for t in range(previous[color]+1,ply+1)],
                wireVersion='monotonic-guard-v1',monotonicMaterialGuard=dict(enabled=True,
                rule='replacement king fraction <= input on the same evaluated sample',
                searchChanged=False,timingChanged=False,beliefChanged=False))
        previous[color] = ply; rows[color].append(row)
        clocks = list(frames[-1]['clocks']); clocks[index] += 1.5
        board.push_uci(move); boards.append(board.copy()); frames.append(make_frame(board,clocks,move))
    replay = dict(frames=frames,result='1/2-1/2',reason='Synthetic audit fixture',timeControl=dict(baseSeconds=180.,incrementSeconds=2.))
    spec = dict(white=True,opponent='fogitos-v5')
    plan = dict(baseSeconds=180.,incrementSeconds=2.,maxOvershootSeconds=.15,maxTransportGapSeconds=2.)
    assert audit(replay,rows,spec,plan)['passed']; rejected = 0
    for kind in ('private','clock','legal','mode','search','budget','failure','atomic'):
        rr=copy.deepcopy(replay); mm=copy.deepcopy(rows); row=mm['white'][0]
        if kind=='private': row['privateInputs'][0]='?'*64
        elif kind=='clock': row['inputClockSeconds']-=1
        elif kind=='legal': row['move']='e1e8'
        elif kind=='mode': row['monotonicMaterialGuard']['enabled']=False
        elif kind=='search': row['monotonicMaterialGuard']['searchChanged']=True
        elif kind=='budget': row['budgetSeconds']+=1
        elif kind=='atomic': row['guards'][0]['output']='b2b3'
        else: rr['failedSide']='black'
        try: audit(rr,mm,spec,plan)
        except AssertionError: rejected+=1
        else: raise AssertionError('Corruption accepted: '+kind)
    return dict(passed=True,negativeControls=rejected,syntheticOnly=True)
