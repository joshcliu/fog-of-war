"""Exact fourth-decision pages against every reply to the modal private repertoire."""
from collections import Counter, defaultdict
from hashlib import sha256
import json
import sqlite3
from pathlib import Path

from benchmarks.greek_gift_model import build_expanded_book as base
from benchmarks.greek_gift_model import expanded_book as book
from benchmarks.v7_opening_tables.verify import referee
from benchmarks.compute_slot import compute_slot

ID='local-v7-private-book-fourth-turn-2026-11-22-v1'
OUT=base.ROOT/'results'/ID
PLAN=base.HERE/'fourth_decision_protocol.json'


def generate(color,lookup,model,output):
    actor=color=='white'
    depth=6+int(not actor)
    board=referee.FowBoard()
    modal={}
    boundaries={}
    checkpoints=defaultdict(set)
    outcomes=Counter()
    layer_checks=Counter()

    def visit(history,ply):
        obs=referee.observation(board,actor)
        history=history+(obs,)
        if ply==depth:
            fen=board.fen(en_passant='fen',promoted=True)
            state=boundaries.get(history)
            if state is None:
                menu={m.uci() for m in referee.fow_moves(board)}
                state=(set(),menu,set(menu))
                boundaries[history]=state
            seen,legal,bad=state
            if fen in seen:return
            if seen:
                assert legal=={m.uci() for m in referee.fow_moves(board)}
            seen.add(fen)
            for move in tuple(bad):
                board.push_uci(move)
                if not board.is_attacked_by(not actor,board.king(actor)):bad.remove(move)
                board.pop()
            return
        if ply==depth-2:
            checkpoints[history].add(board.fen(en_passant='fen',promoted=True))
        if board.turn==actor:
            move=modal.get(history)
            if move is None:
                key=bytes.fromhex(book.event_key(color,history))
                weights=json.loads(lookup.execute('SELECT moves FROM openings WHERE key=?',(key,)).fetchone()[0])
                move=min(weights,key=lambda m:(-weights[m],m))
                modal[history]=move
            choices=[referee.chess.Move.from_uci(move)]
            assert choices[0] in referee.fow_moves(board)
        else:
            choices=referee.fow_moves(board)
        ours=board.turn==actor
        for m in choices:
            child=history+(m.uci(),) if ours else history
            board.push(m)
            end=referee.outcome(board,Counter())
            if end:
                outcomes[end[1]]+=1
            else:
                visit(child,ply+1)
            board.pop()

    visit((),0)
    # Completeness cross-check at the preceding own turn. Independent native
    # census includes *all* trajectories. Select exactly the modal prefixes.
    for events,_,_,worlds in base.records(depth-2):
        decisions=[]
        for i,event in enumerate(events):
            if len(event)!=64:decisions.append((events[:i],event))
        reachable=all(modal.get(prefix)==move for prefix,move in decisions)
        if reachable:
            assert events in checkpoints and len(checkpoints.pop(events))==worlds
            layer_checks['groups']+=1
            layer_checks['memberships']+=worlds
    assert not checkpoints
    counts=Counter()
    tiers=Counter()
    for events,(boards,legal,bad) in boundaries.items():
        k=book.event_key(color,events)
        f=base.features(color,events,legal)
        tier,weights=book.advice(model,color,4,k,f,bad)
        assert set(weights)<=legal and (bad==legal or set(weights).isdisjoint(bad))
        output.execute('INSERT INTO fourth VALUES (?,?,?,?,?,?)',(bytes.fromhex(k),color,tier,json.dumps(weights,sort_keys=True),len(boards),json.dumps(sorted(bad))))
        counts['histories']+=1
        counts['memberships']+=len(boards)
        counts['withCertainLoss']+=bool(bad)
        counts['allMovesLose']+=bad==legal
        tiers[tier]+=1
    output.commit()
    return dict(side=color,counts=counts,tiers=tiers,earlierTerminalLines=outcomes,verifiedAgainstNativeAtThird=layer_checks)


def main():
    p=base.read(PLAN)
    with compute_slot(ID):
        assert base.pilot.hash_file(base.OUT/'provenance.json')==p['base']
        original=base.read(base.OUT/'provenance.json')
        for f in ('shallow.sqlite','priors.json'):
            path=base.OUT/f
            assert base.pilot.hash_file(path)==original['files'][str(path.relative_to(base.ROOT))]
        OUT.mkdir(exist_ok=False)
        base.dump(OUT/'protocol.json',p)
        db=sqlite3.connect((base.OUT/'shallow.sqlite').resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
        result=sqlite3.connect(OUT/'fourth.sqlite')
        result.execute('CREATE TABLE fourth(key BLOB PRIMARY KEY, side TEXT, tier TEXT, moves TEXT, worlds INTEGER, certainLoss TEXT) WITHOUT ROWID')
        model=base.read(base.OUT/'priors.json')
        layers=[]
        for side in base.SIDES:
            summary=generate(side,db,model,result)
            layers.append(summary)
            print(summary,flush=True)
        assert result.execute('pragma integrity_check').fetchone()==('ok',)
        result.close()
        db.close()
        base.dump(OUT/'result.json',dict(layers=layers,sha256=base.pilot.hash_file(OUT/'fourth.sqlite'),source=base.pilot.hash_file(Path(__file__)),
            interpretation='Complete for all legal opponent replies to the modal three-move private repertoire. Sampled nonmodal choices may leave these pages. No fourth-turn playing result.'))


if __name__=='__main__': main()
