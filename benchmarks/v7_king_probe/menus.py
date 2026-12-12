"""Count checks the two archived proposals missed, using the board only for diagnosis."""
from collections import Counter
from pathlib import Path

from benchmarks.v7_king_probe.defenses import features
from benchmarks.v7_king_probe.study import (ROOT, OUT, PANELS, archive, chess,
                                           guaranteed_attacks, read, referee, roster)


def run():
    frozen=read(OUT/'result.json')
    assert frozen['choices']==archive.digest(OUT/'choices.json')
    checked=[]
    for row in read(OUT/'choices.json'):
        case=roster(row['panel'])[row['index']]
        frames=case['prefix']
        board=referee.FowBoard()
        counts=Counter([referee.position_key(board)])
        for f in frames[1:]:
            board.push(board.parse_uci(f['move']))
            counts[referee.position_key(board)]+=1
        white=board.turn
        assert white==(case['side']=='white')
        seat=case['side']
        rival='black' if white else 'white'
        assert referee.observation(board,white)==frames[-1][seat]
        assert referee.observation(board,not white)==frames[-1][rival]
        checks=[]
        for move in referee.fow_moves(board):
            mask,_=guaranteed_attacks(frames[-1][seat],white,move.uci())
            board.push(move)
            key=referee.position_key(board)
            counts[key]+=1
            if not referee.outcome(board,counts):
                x=features(board,move,frames[-1][rival],referee.observation(board,not white))
                if x:
                    offered=move.uci() in row['actions']
                    guaranteed=bool(mask & (1<<board.king(not white)))
                    checks.append(dict(action=move.uci(),offered=offered,guaranteed=guaranteed,**x))
            counts[key]-=1
            board.pop()
        checked.append(dict(panel=row['panel'],index=row['index'],ply=case['ply'],side=seat,checks=checks))
    def summarize(rows):
        return dict(origins=len(rows),anyCheck=sum(bool(r['checks']) for r in rows),
                    proposedCheck=sum(any(c['offered'] for c in r['checks']) for r in rows),
                    omittedOnly=sum(bool(r['checks']) and not any(c['offered'] for c in r['checks']) for r in rows),
                    hiddenOmitted=sum(any(not c['offered'] and c['cue']!='visible' for c in r['checks']) for r in rows),
                    noSafeCheckerCapture=sum(any(not c['offered'] and not c['captures'] for c in r['checks']) for r in rows),
                    forcedOmitted=sum(any(not c['offered'] and not c['safe'] for c in r['checks']) for r in rows))
    output=dict(summary=summarize(checked),byPanel={p:summarize([r for r in checked if r['panel']==p]) for p in PANELS},
                cases=checked,source=archive.digest(Path(__file__)),pairedResult=archive.digest(OUT/'result.json'),
                meaning='A true-board inventory of all legal moves at 48 old forks. We exclude any move ending the game immediately, including losses and draws. Hidden refers to the checker at the defending decision. A forced check allows zero replies keeping the defending king safe. An uncapturable checker can still be blocked or evaded. Unplayed checks have no game score.')
    archive.write(OUT/'all-legal-checks.json',output)
    print(output['summary'])


if __name__=='__main__':
    run()
