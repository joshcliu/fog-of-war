"""Enumerate Black's exact private position set and join it to the closed opening match."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path

from benchmarks.v7_alias_attack.local_check import ROOT, digest, referee, write
from benchmarks.v7_opening_best_response.attack_lines import Line


MATCH=ROOT/'results/local-v7-short-attack-best-response-2026-11-27-v1'
PREFIX=('c2c3','d7d5','d1a4')


def signature(line):
    return line.views[1],line.moves[1::2],tuple(sorted(m.uci() for m in referee.fow_moves(line.board)))


def losses(line):
    result=set()
    for move in referee.fow_moves(line.board):
        after=line.play(move.uci())
        if after.outcome()==('1-0','King capturable'):
            result.add(move.uci())
    return result


def positions():
    root=Line.start()
    real=root
    for m in PREFIX:
        real=real.play(m)
    target=signature(real)
    worlds={}
    sequences=Counter()
    for first in referee.fow_moves(root.board):
        w=root.play(first.uci())
        if w.views[1]!=real.views[1][:2] or w.outcome():
            continue
        b=w.play('d7d5')
        if b.views[1]!=real.views[1][:3] or b.outcome():
            continue
        for second in referee.fow_moves(b.board):
            line=b.play(second.uci())
            if line.outcome() or signature(line)!=target:
                continue
            key=referee.position_key(line.board)
            sequences[key]+=1
            if key not in worlds:
                worlds[key]=line
    vulnerable=losses(real)
    loss_counts=Counter()
    for line in worlds.values():
        loss_counts.update(losses(line))
    return real,dict(privateBoards=len(worlds),privateSequences=sum(sequences.values()),legal=list(target[2]),
               boardsContainingQueenOnA4=sum(line.board.piece_at(referee.chess.A4)==referee.chess.Piece.from_symbol('Q')
                                             for line in worlds.values()),
               trueBoardDefenses=sorted(set(target[2])-vulnerable),
               safeInEveryBoard=sorted(set(target[2])-set(loss_counts)),
               losingBoardsPerReply={move:loss_counts[move] for move in target[2]})


def run():
    real,coverage=positions()
    closed=json.loads((MATCH/'result.json').read_bytes())
    assert closed.get('holdoutGames')==96
    pins={}
    trials=defaultdict(list)
    for stage in ('selection','test'):
        rows=json.loads((MATCH/stage/'closed.json').read_bytes())
        for r in rows:
            if r['side']!=0 or r['arm']=='native':
                continue
            path=MATCH/stage/f"{r['block']}-{r['arm']}-white"/'game.json.gz'
            pins[str(path.relative_to(ROOT))]=digest(path)
            with gzip.open(path,'rt') as f:
                game=json.load(f)
            actual=[f['move'] for f in game['frames'][1:5]]
            if tuple(actual[:3])!=PREFIX:
                trials[stage].append(dict(seed=r['seed'],reached=False,firstFour=actual,points=r['points']))
                continue
            assert tuple(f['black'] for f in game['frames'][:4])==real.views[1]
            row=game['trace'][3]
            reply=actual[3]
            assert reply==row['move'] and row['decisionSource']=='search'
            loses=reply not in coverage['trueBoardDefenses']
            assert loses==(r['early'] and r['plies']==4)
            trials[stage].append(dict(seed=r['seed'], reached=True, reply=reply, loses=loses, points=r['points'],
               positions=row['positions'],roots=row['rootWorlds'],fresh=row['freshWorlds'],
               carried=row['carriedWorlds']-row['offPathWorlds'],iterations=row['iterations'],
               assigned=row['strategy'].get(reply,0)))
    export=dict(coverage=coverage,samples=trials,matchedArchives=pins,
                policySha256=closed['sha256'],scriptSha256=digest(Path(__file__)))
    write(MATCH/'queen-diagonal-review.json',export)


if __name__=='__main__':
    run()
