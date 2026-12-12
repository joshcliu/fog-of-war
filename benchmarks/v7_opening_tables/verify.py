"""Decode every shallow table membership and compare it with the independent referee."""
from collections import Counter,defaultdict
import gzip
from hashlib import sha256
import json
from pathlib import Path
import sys

from benchmarks.compute_slot import ROOT, compute_slot

sys.path.insert(0,str(ROOT/"vendor/mit-starter"))
import referee

chess=referee.chess
CENSUS="local-v7-opening-tables-contract-2026-11-22-v1"


def decode(path):
    with gzip.open(path,"rb") as f:
        def integer():
            value=0
            for k in range(10):
                b=f.read(1)
                if len(b)!=1:raise ValueError("truncated integer")
                v=b[0]
                value|=(v&127)<<(7*k)
                if v<128:return value
            raise ValueError("oversize integer")
        assert f.read(5)==b"FOWB1"
        ply=integer()
        views=[f.read(64).decode() for _ in range(integer())]
        histories=[()]
        for _ in range(integer()):
            parent,token=integer(),integer()
            if token & 0x80000000:
                promotion=(token>>12)&7
                event=chess.Move(token&63,(token>>6)&63,promotion=promotion or None).uci()
            else:
                event=views[token]
            histories.append(histories[parent]+(event,))
        boards=[]
        for _ in range(integer()):
            pieces=f.read(32)
            board=referee.FowBoard(None)
            promoted,rights,ep,turn,halfmove,fullmove=[integer() for _ in range(6)]
            for sq in chess.SQUARES:
                symbol=(pieces[sq//2]>>(4*(sq%2)))&15
                if symbol:
                    board.set_piece_at(sq,chess.Piece(symbol&7,bool(symbol&8)),bool(promoted&(1<<sq)))
            board.castling_rights=rights;board.ep_square=ep-1 if ep else None;board.turn=bool(turn)
            board.halfmove_clock=halfmove;board.fullmove_number=fullmove
            boards.append(board.fen(en_passant="fen",promoted=True))
        table={}
        while (h:=integer())!=0:
            assert histories[h] not in table
            last=0;members=[]
            for _ in range(integer()):
                last+=integer();members.append(boards[last])
            assert len(set(members))==len(members)
            table[histories[h]]=set(members)
        assert not f.read(1)
    return ply,table


def oracle(depth):
    actor=(depth%2==0)
    result=defaultdict(set)
    board=referee.FowBoard()
    def visit(history):
        history+= (referee.observation(board,actor),)
        if len(board.move_stack)==depth:
            result[history].add(board.fen(en_passant="fen",promoted=True))
            return
        for move in referee.fow_moves(board):
            child=history+(move.uci(),) if board.turn==actor else history
            board.push(move)
            if referee.outcome(board,Counter()) is None:visit(child)
            board.pop()
    visit(())
    return dict(result)


def main():
    with compute_slot("Verify decoded native opening memberships against the referee"):
        p=ROOT/".build"/CENSUS
        levels=[]
        for depth in range(4):
            source=p/f"decision-{depth}.gz"
            ply,actual=decode(source)
            assert ply==depth and actual==oracle(depth)
            levels.append(dict(ply=ply,keys=len(actual),memberships=sum(map(len,actual.values())),sha256=sha256(source.read_bytes()).hexdigest()))
        path=ROOT/"results"/CENSUS/"referee-roundtrip.json"
        with path.open("x") as f:
            json.dump(dict(levels=levels,code=sha256(Path(__file__).read_bytes()).hexdigest()),f,indent=2)
        print(levels)


if __name__=="__main__":
    main()
