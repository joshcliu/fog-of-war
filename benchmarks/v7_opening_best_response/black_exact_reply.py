"""Prepare Black's move when its full private transcript identifies the true game."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
import random
import statistics
from pathlib import Path
import sys

from benchmarks.v7_opening_best_response import defended_policy as base
from benchmarks.v7_target_structure import queen_diagonal_audit as boards

ID='local-v7-black-exact-reply-preparation-2026-11-27-v1'
PLAN=base.PLANS/(ID+'.json')
OUT=base.ROOT/'results'/ID
BRANCH=('d2d4','d7d5','c2c4')


def line(moves):
    l=boards.Line.start()
    for m in moves:
        l=l.play(m)
    return l


def private(l,side):
    seat=0 if side=='white' else 1
    menu=tuple(sorted(m.uci() for m in base.referee.fow_moves(l.board))) if l.board.turn==(seat==0) else ()
    return l.views[seat], l.moves[seat::2], menu


def certificate():
    qg=line(BRANCH)
    root=boards.Line.start()
    # Enumerate every White action at both turns, conditional only on Black's own d5.
    feasible=[]
    for first in base.referee.fow_moves(root.board):
        a=root.play(first.uci())
        if 'd7d5' not in {m.uci() for m in base.referee.fow_moves(a.board)}:
            continue
        b=a.play('d7d5')
        for second in base.referee.fow_moves(b.board):
            c=b.play(second.uci())
            if not c.outcome() and private(c,'black')==private(qg,'black'):
                feasible.append(c.moves)
    assert feasible==[BRANCH]
    # Enumerate White's knowledge after each possible Black second move, allowing
    # every legal Black first move while preserving White's complete observations.
    first=root.play('d2d4')
    white_groups=defaultdict(list)
    for action in base.referee.fow_moves(first.board):
        a=first.play(action.uci())
        if 'c2c4' not in {m.uci() for m in base.referee.fow_moves(a.board)}:
            continue
        b=a.play('c2c4')
        for reply in base.referee.fow_moves(b.board):
            f=b.play(reply.uci())
            if not f.outcome():
                white_groups[private(f,'white')].append(f.moves)
    group=white_groups[private(qg.play('e7e6'),'white')]
    assert len(group)==19 and all(h[:3]==BRANCH for h in group)
    assert len(white_groups[private(qg.play('d5c4'),'white')])==1
    key=hashlib.sha256(b'v7-opening-v1/black').digest()
    key=base.key(key,'-',qg.views[1][:2])
    key=base.key(key,'d7d5',qg.views[1][2:4])
    return dict(input=key.hex(),compatibleBlackHistories=[list(h) for h in feasible],
                indistinguishable=sorted(h[-1] for h in group),captureWhiteHistories=1)


def register():
    parent=json.loads(base.PLAN.read_bytes())
    pins=dict(parent['pins'])
    for f in (Path(__file__).resolve(),base.PLAN,Path(boards.__file__).resolve()):
        pins[str(f.relative_to(base.ROOT))]=base.digest(f)
    proof=certificate()
    base.write(PLAN,dict(id=ID,pins=pins,proof=proof,train=parent['train'],test=parent['test'],
              gradeDepth=12,bootSeed=3471200001,reference=BRANCH,engine=parent['engine'],
              question='Can Black exploit the single White information set shared by 19 distinct continuations of the Queen’s Gambit? Black knows the complete board and move history from its own private inputs before choosing. Estimate the value of changing Black’s ordinary quiet reply conditional on what timed White v7 plays at this exact information set.',
              design='Replay the 100 development games. At this exact Black information set and for native moves in the 19-way alias, pool White replies across all native Black quiet moves. Verify the full White transcript, legal menu and clocks/seat metadata before transfer. Give historical seeds equal weight. For each of the 19 moves evaluate the resulting board and the board after each observed White reply using one-thread Stockfish depth 12 with independent search state on each FEN and fog terminal overrides. Choose highest mean value after actual responses among moves with mean gain against best-defense proxy >=0 relative to historical native, then break ties by strongest best-defense value and lexical UCI. Require at least 12 eligible development games and an advantage of observed over best-defense gain >=0.02, positive observed gain, else stop. Freeze the ordinary-protocol player that changes only other quiet proposals at this private key; native capture and all other play retained.',
              gate='On the separate 50-game assessment archive require at least 8 eligible games, at least 4 actual changes, nonnegative best-defense average, a response-specific premium >=0.02, and a strictly positive lower 95% paired game bootstrap on the positional value gain. Report all-start and reached estimates and W/D/L only for subsequent causal matches. Same third archive has informed earlier hypotheses and is development evidence. A pass earns a fresh prospective causal match vs v7. No retuning on this file.',
              next='If it qualifies, compare the frozen policy vs ordinary play from fresh seeds at 180+2. Compare independently with the earlier Black empirical-disagreement policy before any combined checkpoint.'))


def archived(p,split):
    options=set(p['proof']['indistinguishable'])
    key=private(line(BRANCH+('e7e6',)),'white')
    rows=[]
    for case in p[split]:
        with gzip.open(base.ROOT/case['source'],'rt') as f:
            game=json.load(f)
        assert game['white']==game['black']=='v7' and game['timeControl']=={'baseSeconds':180,'incrementSeconds':2}
        frames=game['frames']
        if len(frames)<6:
            continue
        opening=tuple(f['move'] for f in frames[1:5])
        if opening[:3]!=BRANCH or opening[3] not in options:
            continue
        real=line(opening)
        assert real.views[1]==tuple(f['black'] for f in frames[:5])
        assert key==private(real,'white') and key[0]==tuple(f['white'] for f in frames[:5])
        assert frames[5]['move'] in key[2]
        rows.append((case['seed'],opening[-1],frames[5]['move']))
    return rows


def grade(grader,move,reply=None):
    l=line(BRANCH+(move,)+(tuple() if reply is None else (reply,)))
    return grader.value(l.board,'black',l.outcome())


def scores(grader,rows,move):
    return [dict(seed=s,native=m,reply=r,switched=move!=m,
                 observed=grade(grader,move,r)-grade(grader,m,r),
                 sound=grade(grader,move)-grade(grader,m)) for s,m,r in rows]


def summarize(rows):
    after=statistics.mean(r['observed'] for r in rows)
    sound=statistics.mean(r['sound'] for r in rows)
    return dict(observed=after,sound=sound,premium=after-sound,switches=sum(r['switched'] for r in rows))


def run():
    p=json.loads(PLAN.read_bytes())
    assert p['proof']==certificate() and all(base.digest(base.ROOT/f)==h for f,h in p['pins'].items())
    OUT.mkdir(exist_ok=False)
    training=archived(p,'train')
    if len(training)<12:
        base.write(OUT/'result.json',dict(qualifies=False,reason='fewer than twelve training games',count=len(training)))
        return
    with base.chess.engine.SimpleEngine.popen_uci([str(base.ROOT/p['engine'])],timeout=30) as e:
        e.configure({'Threads':1,'Hash':16})
        grader=base.Grader(e,p['gradeDepth'])
        options=p['proof']['indistinguishable']
        report={m:summarize(scores(grader,training,m)) for m in options}
        kept=[m for m in options if report[m]['sound']>=0]
        best=min(kept,key=lambda m:(-report[m]['observed'],-report[m]['sound'],m))
        first=dict(best=best,train=report[best],allMoves=report,trainN=len(training),
                   trainReplies=dict(sorted(Counter(r for _,_,r in training).items())))
        base.write(OUT/'development.json',first)
        if report[best]['observed']<=0 or report[best]['premium']<.02:
            base.write(OUT/'result.json',dict(qualifies=False,stage='development',best=best,train=report[best]))
            return
        table={'white':{},'black':{p['proof']['input']:{m:best for m in options if m!=best}}}
        base.write(OUT/'policy.json',table)
        with (OUT/'player.py').open('x') as f:
            f.write(base.make_player(table,2))
        base.write(OUT/'frozen.json',dict(move=best,policy=base.digest(OUT/'policy.json'),player=base.digest(OUT/'player.py')))
        assessment=archived(p,'test')
        rows=scores(grader,assessment,best)
    if not rows:
        base.write(OUT/'result.json',dict(qualifies=False,stage='assessment',count=0))
        return
    result=summarize(rows)
    rng=random.Random(p['bootSeed'])
    gains=[r['observed'] for r in rows]
    boot=sorted(statistics.mean(rng.choices(gains,k=len(gains))) for _ in range(10000))
    base.write(OUT/'result.json',dict(stage='assessment',sample=len(rows),total=len(p['test']),best=best,
                   assessment=result,allStartsObserved=sum(gains)/len(p['test']),reached95=[boot[249],boot[9749]],
                   qualifies=len(rows)>=8 and result['switches']>=4 and result['sound']>=0
                   and result['premium']>=.02 and boot[249]>0,rows=rows))


if __name__=='__main__':
    if sys.argv[1:]==['register']:
        register()
    elif not sys.argv[1:]:
        with base.compute_slot(ID):
            run()
    else:
        raise SystemExit('use register or no arguments')
