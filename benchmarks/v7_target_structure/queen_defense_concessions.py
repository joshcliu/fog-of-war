"""Inspect all White opening lines with the same Black inputs as c3, d5, Qa4."""
from collections import Counter, defaultdict
from pathlib import Path

from benchmarks.v7_target_structure import queen_diagonal_audit as book

ID = 'local-v7-queen-defense-concessions-2026-11-27-v1'
VALUES = {1:1,2:3,3:3,4:5,5:9,6:0}
REPLIES = ('b8c6','c7c6','g8f6','c7c5')


def gain(board, move):
    piece = board.piece_at(move.to_square)
    value = 1 if board.is_en_passant(move) else VALUES[piece.piece_type]
    if move.promotion:
        value += VALUES[move.promotion]-1
    return value


def best_capture(line):
    end=line.outcome()
    if end:
        assert end==('1-0','King capturable')
        return {'won':True}
    best=0
    choices=[]
    for m in book.referee.fow_moves(line.board):
        if not line.board.is_capture(m):
            continue
        after=line.play(m.uci())
        outcome=after.outcome()
        if outcome and outcome[0]!='1-0':
            continue
        if outcome:
            return dict(won=True,move=m.uci())
        replies=[gain(after.board,r) for r in book.referee.fow_moves(after.board)
                 if r.to_square==m.to_square and after.board.is_capture(r)
                 and after.play(r.uci()).outcome()!=('1-0','King capturable')]
        net=gain(line.board,m)-max([0,*replies])
        if net>best:
            choices=[]; best=net
        if net==best and net>0:
            choices.append(m.uci())
    return dict(won=False,net=best,moves=choices)


def run():
    root=book.Line.start()
    reference=root
    for m in book.PREFIX:
        reference=reference.play(m)
    key=book.signature(reference)
    worlds={}
    histories=0
    for first in book.referee.fow_moves(root.board):
        a=root.play(first.uci())
        if a.views[1]!=reference.views[1][:2]:
            continue
        b=a.play('d7d5')
        if b.views[1]!=reference.views[1][:3]:
            continue
        for second in book.referee.fow_moves(b.board):
            l=b.play(second.uci())
            if l.outcome() or book.signature(l)!=key:
                continue
            histories+=1
            pos=book.referee.position_key(l.board)
            if pos not in worlds:
                worlds[pos]=dict(moves=[],replies={m:best_capture(l.play(m)) for m in REPLIES})
            worlds[pos]['moves'].append([first.uci(),second.uci()])
    assert len(worlds)==119 and histories==203
    totals={}
    for reply in REPLIES:
        hist=Counter('king' if r['won'] else str(r['net']) for w in worlds.values() if (r:=w['replies'][reply]))
        totals[reply]=dict(sorted(hist.items()))
    def advantage(w,m):
        r=w['replies'][m]
        return r['won'] or r['net']>=3
    output=book.ROOT/'results'/(ID+'.json')
    book.write(output,dict(method='Exact postgame enumeration on initial White moves bracketing ...d5. All displayed lines share every Black observation, previous own move, and legal move menu with the queen opening. For the four frequently recorded replies, count immediate king wins or available White captures net of the most expensive legal immediate Black recapture on the arrival square. White may decline to capture. This ignores positional compensation, off-square counterattacks and subsequent recaptures. No private player policy or game score is inferred.',
              pins={str(p.relative_to(book.ROOT)):book.digest(p) for p in [Path(__file__).resolve(),Path(book.__file__).resolve(),book.ROOT/'vendor/mit-starter/referee.py']},
              compatibleHistories=histories,compatibleBoards=len(worlds),scoreByReply=totals,
              gainsPieceOrKingOnBothBlocks=sum(all(advantage(w,m) for m in REPLIES[:2]) for w in worlds.values()),
              worlds=list(worlds.values())))


if __name__=='__main__':
    run()
