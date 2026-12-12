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
                assert row['wireVersion'] == 'streaming-recovery-v1'
                assert row['privateInputs'] == [observation(boards[t], side) for t in range(previous+1, ply+1)]
                info=row['streamingRecovery'];assert info['enabled'] and info['calls']<=8
                assert row['currentWorlds']==(info['mainWorlds'] or info['witnessWorlds'])
                assert row['mainCurrentWorlds']==info['mainWorlds']
                assert info['recoverySeconds']<=.80
                if info['usingWitnesses']:
                    assert info['mainWorlds']==0 and info['witnessWorlds']==len(info['witnesses'])>0
                    assert row['snapshot']['coverage']=='witness'
                    assert set(row['roots'])<={w[0] for w in info['witnesses']}
                    start=info['checkpointPly'];assert 0<=start<ply and ply-start<=128
                    for target,initial,path in info['witnesses']:
                        hypothetical=FowBoard(initial)
                        assert observation(hypothetical,side)==frames[start][color]
                        assert len(path)==ply-start
                        for t,action in enumerate(path,start+1):
                            m=chess.Move(action[0],action[1],promotion=action[2] or None)
                            assert m in fow_moves(hypothetical)
                            if (t%2==1)==side:assert m.uci()==frames[t]['move']
                            hypothetical.push(m);assert observation(hypothetical,side)==frames[t][color]
                        assert hypothetical.fen(en_passant='xfen')==FowBoard(target).fen(en_passant='xfen')
                else:
                    assert not info['witnesses']
                    assert row['snapshot']['coverage']!='witness'
                previous = ply
        reports[color] = dict(decisions=len(rows), sources=dict(sources), errors=dict(errors),
            emptyBeliefDecisions=empty, completedPrunes=completed, changedPrunes=changed,
            incompleteGuards=incomplete, maxTransportGapSeconds=maximum_gap)
    return dict(passed=True, privateInputsChecked=True, legalMovesChecked=True, clocksChecked=True,
        noForfeits=True, decisionAudit=reports, refereeTruthUsedOnlyAfterDecisions=True)

