"""Open referee data only after the 48 decisions are sealed. Grade from the mover's seat."""
from collections import Counter
import math
from pathlib import Path

import chess
import chess.engine


def grade(cases,done,labels,endings,engine):
    counts=Counter(); rows=[]
    if set(done)!=set(labels) or set(labels)!=set(endings) or len(done)!=48:
        raise ValueError('Incomplete held-out diagnostic')
    with chess.engine.SimpleEngine.popen_uci(str(engine),timeout=15) as sf:
        sf.configure({'Threads':1,'Hash':16})
        for case in cases:
            key=case['id'];label=labels[key]
            arms=done[key]['arms'];stock=arms['stock'];test=arms['verify']
            if case['turns'][-1]['move'] is not None or label['turn']!=len(case['turns']):
                raise ValueError('Private target or grading endpoint mismatch')
            if test.get('deepCheckFailed'):raise ValueError(('Verifier worker failure',key))
            counts['completedComparisons']+=bool(test.get('completeSupportDone'))
            counts['verificationOverrides']+=bool(test.get('deepOverride'))
            counts['attempts']+=bool(test.get('completeSupportSlice'))
            a,b=stock['choice'],test['choice']
            if '-' in (a,b):
                counts['ordinaryDecisionUnavailable']+=1
                continue
            for move in (a,b):
                if move not in endings[key]:raise ValueError(('Illegal move',key,move))
            counts['stockMatchedArchive']+=a==label['archived']
            counts['pairedDecisions']+=1
            if a==b:continue
            counts['changes']+=1
            mediated=bool(test.get('deepOverride'))
            counts['verifiedChanges']+=mediated
            def value(move):
                board=chess.Board(label['fen'])
                side=board.turn
                ending=endings[key][move]
                if ending:
                    result,reason=ending
                    value=0 if result=='1/2-1/2' else (1 if (result=='1-0')==side else -1)
                    return value,reason=='King capturable' and value==-1
                # The move was validated with the Fog of War referee. The deeper
                # audit uses the post-move FEN on a new engine game for each move.
                board.push(chess.Move.from_uci(move))
                info=sf.analyse(board,chess.engine.Limit(depth=10),game=object())
                if info.get('depth',0)<10 and not info['score'].is_mate():raise ValueError(('Truncated grade',key,move))
                cp=info['score'].pov(side).score(mate_score=100000)
                return math.tanh(cp/600),False
            before,h0=value(a);after,h1=value(b)
            gain=after-before;sign=int(gain>=.1)-int(gain<=-.1)
            counts['newKingExposures']+=h1 and not h0
            counts['better']+=sign==1;counts['worse']+=sign==-1
            counts['verifiedNet']+=sign*mediated
            rows.append(dict(id=key,stock=a,challenger=b,delta=gain,mediated=mediated,newExposure=h1 and not h0))
    passed=(counts['completedComparisons']>=8 and counts['verifiedChanges']>=3 and counts['newKingExposures']==0
            and counts['better']-counts['worse']>=2 and counts['verifiedNet']>=2)
    return dict(passed=passed,counts=dict(counts),changed=rows)
