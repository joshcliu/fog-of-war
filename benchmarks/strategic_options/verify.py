"""Independent rule, probability and private-history checks for the compiled planner."""
from collections import Counter, defaultdict
import math
from time import monotonic
import chess
from referee import FowBoard, fow_moves, observation, outcome
from benchmarks.contextual_search.check_reply import expected


def ending(b, hero):
    t=outcome(b,Counter())
    if t is None:return None
    return 0 if t[0]=='1/2-1/2' else (1 if (t[0]=='1-0')==hero else -1)


def known(board, move):
    side=board.turn
    seen={i for i,v in enumerate(observation(board,side)) if v!='?'}|{move.from_square,move.to_square}
    child=board.copy(stack=False)
    child.push(move)
    king=child.king(side)
    return any(src in seen and set(chess.SquareSet(chess.between(src,king)))<=seen for src in child.attackers(not side,king))


def reply_edges(b,odds,head):
    menu=fow_moves(b)
    keys=[m.from_square+(m.to_square<<6)+((m.promotion or 0)<<12) for m in menu]
    raw=expected(observation(b,b.turn),b.turn,keys,odds,head)
    safe=[0. if known(b,m) else w for m,w in zip(menu,raw)]
    if not sum(safe):safe=raw
    return [(m,w/sum(safe)) for m,w in zip(menu,safe) if w]


def leaf(b,hero,odds,head):
    terminal=ending(b,hero)
    if terminal is not None:return terminal
    material=sum(w*(len(b.pieces(t,hero))-len(b.pieces(t,not hero))) for t,w in enumerate((0,1,3,3,5,9)) if t)
    v=.65*math.tanh(material/8)
    if not b.is_attacked_by(hero,b.king(not hero)):return v
    win=0.
    for m,w in reply_edges(b,odds,head):
        b.push(m)
        # Only immediate king capture is added to the leaf estimate.
        if b.is_attacked_by(hero,b.king(not hero)):win+=w
        b.pop()
    return v+(1-v)*win


def independently_solve(boards,move,odds,head):
    groups=defaultdict(list)
    utility=terminal_mass=0.
    live=[b for b in boards if ending(b,b.turn) is None]
    for src in live:
        b=src.copy(stack=False);hero=b.turn;b.push_uci(move)
        end=ending(b,hero)
        if end is not None:
            utility+=end/len(live);terminal_mass+=1/len(live);continue
        first=observation(b,hero)
        for m,w in reply_edges(b,odds,head):
            w/=len(live);b.push(m)
            end=ending(b,hero)
            if end is not None:
                utility+=w*end;terminal_mass+=w
            else:
                vals={}
                for a in fow_moves(b):
                    b.push(a);vals[a.uci()]=leaf(b,hero,odds,head);b.pop()
                groups[first+'|'+observation(b,hero)].append((w,vals))
            b.pop()
    answers={}
    for h,items in groups.items():
        common=set.intersection(*(set(values) for _,values in items))
        vals={m:sum(w*values[m] for w,values in items) for m in common}
        best=max(vals.values())
        utility+=best
        answers[h]=(vals,best,sum(w for w,_ in items))
    return utility,terminal_mass,answers


def mechanics(engine):
    from benchmarks.strategic_options.survey import ROOT,model_paths
    from benchmarks.submission_composition.study import read
    odds,head=map(read,model_paths());weights=head['weights']
    # Use an actual root sample from a previous development archive plus fog rule edge cases.
    old=read(ROOT/'benchmarks/plans/sketch5-full-menu-release-2026-11-17-v1.json')
    c=old['cases']['4'];import json
    with (ROOT/c['sourceFolder']/'candidate.jsonl').open() as f:
        row=next(r for r in map(json.loads,f) if r['ply']==c['ply'])
    boards=[FowBoard(f) for f in row['roots'][:4]]
    boards.extend(FowBoard(f) for f in ['4k3/8/8/8/8/8/8/R3K2R w KQ - 0 1',
                                        '6k1/8/8/5pP1/8/8/8/K7 w - f6 0 1',
                                        '8/2P3k1/8/8/8/8/8/3K4 w - - 0 1',
                                        'r6k/8/8/8/8/8/1K6/B7 w - - 99 50'])
    transitions=0
    for b in boards:
        view=observation(b,b.turn);moves=fow_moves(b)
        choices=[m.uci() for m in moves]
        features,live=engine.profile([b.fen(en_passant='fen')],view,choices,monotonic()+10)
        if not live:
            assert ending(b,b.turn) is not None;continue
        for m in moves:
            assert known(b,m)==bool(engine.lib.options_known(b.fen(en_passant='fen').encode(),m.uci().encode()))
            hero=b.turn;b.push(m);end=ending(b,hero)
            danger=0.;check=0.
            if end is None:
                check=float(b.is_attacked_by(hero,b.king(not hero)))
                responses=fow_moves(b)
                for r in responses:
                    b.push(r)
                    if not b.is_attacked_by(hero,b.king(not hero)) and b.halfmove_clock<100:
                        danger+=b.is_attacked_by(not hero,b.king(hero))/len(responses)
                    b.pop();transitions+=1
            b.pop()
            assert max(abs(x-y) for x,y in zip(features[m.uci()],[float(end==-1),check,danger]))<1e-9
    twins=[FowBoard(f) for f in ('7k/8/8/8/8/8/P7/K7 w - - 0 1','6k1/8/8/8/8/8/P7/K7 w - - 0 1')]
    assert len({observation(b,True) for b in twins})==1
    view=observation(twins[0],True)
    result,reason=engine.evaluate([b.fen() for b in twins],view,'a2a4',monotonic()+5)
    val,tm,table=independently_solve(twins,'a2a4',odds,weights)
    assert reason=='complete' and abs(result['value']-val)<1e-9 and abs(result['terminal']-tm)<1e-9
    assert result['byView'].keys()==table.keys()
    for h,(m,w) in result['byView'].items():
        vals,best,mass=table[h]
        assert abs(w-mass)<1e-9 and abs(vals[m]-best)<1e-10
    late,_=engine.profile([twins[0].fen()],view,['a2a4'],monotonic()-1)
    assert late is None
    return dict(sampleBoards=len(boards),profileReplyEdges=transitions,conditionalGroups=len(table),
                conditionalValue=val,matchedIndependentOracle=True,expiredBeforeMove=True)
