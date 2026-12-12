"""Solve a short hidden-king ending with exact history since the last irreversible move."""
from collections import Counter
from time import monotonic

import chess
from referee import FowBoard, fow_moves, observation, outcome, position_key
from research.contingent_king_search import child, search_world, shared_plan


def private_context(white, views, actions):
    """Actions map a pre-move ply to the actor's own UCI move."""
    king="K" if white else "k"
    home=chess.E1 if white else chess.E8
    rook="R" if white else "r"
    corners=(chess.A1,chess.H1) if white else (chess.A8,chess.H8)
    rights={s for s in corners}
    enemy_count=16
    anchor=None
    for ply,view in enumerate(views):
        if view[home]!=king:
            rights.clear()
        rights={s for s in rights if view[s]==rook}
        if ply not in actions:
            continue
        m=chess.Move.from_uci(actions[ply])
        piece=view[m.from_square]
        target=view[m.to_square]
        assert piece not in "-?" and piece.isupper()==white and target!="?"
        pawn=piece.lower()=="p"
        captured=target!="-" or (pawn and m.from_square%8!=m.to_square%8)
        enemy_count-=int(captured)
        if (captured or pawn) and enemy_count==1 and not rights:
            anchor=ply+1
    assert 1<=enemy_count<=16
    return (anchor if enemy_count==1 else None),len(rights)


def reconstruct(white,views,actions,anchor,deadline,limit=256):
    view=views[anchor]
    template=FowBoard(None)
    template.turn=not white
    template.fullmove_number=1+anchor//2
    assert template.halfmove_clock==0 and not template.castling_rights
    for s,p in enumerate(view):
        if p.isalpha() and p.isupper()==white:
            template.set_piece_at(s,chess.Piece.from_symbol(p))
    hidden="k" if white else "K"
    possible=[s for s,p in enumerate(view) if p==hidden] or [s for s,p in enumerate(view) if p=="?"]
    histories=[]
    for s in possible:
        b=template.copy(stack=False);b.set_piece_at(s,chess.Piece(chess.KING,not white))
        counts=Counter({position_key(b):1})
        if observation(b,white)==view and outcome(b,counts) is None:
            histories.append((b,counts))
    peak=len(histories)
    for ply in range(anchor,len(views)-1):
        successors=[]
        for b,counts in histories:
            if monotonic()>=deadline:
                return None,"time",peak
            menu=fow_moves(b)
            if b.turn==white:
                ours=chess.Move.from_uci(actions[ply])
                menu=[ours] if ours in menu else []
            for m in menu:
                post, ledger=child(b,m,counts)
                if outcome(post,ledger) is not None or observation(post,white)!=views[ply+1]:
                    continue
                successors.append((post,ledger))
                if len(successors)>limit:
                    return None,"history limit",len(successors)
        histories=successors;peak=max(peak,len(histories))
    if not histories:
        raise ValueError("empty reconstruction from a certified irreversible anchor")
    return histories,"complete",peak


def find_win(histories, menu, oracle, deadline):
    direct=set(menu)
    for board,_ in histories:
        draw=oracle.get(board.fen(en_passant="fen",promoted=True))
        direct.intersection_update(m for m,y in draw.items() if y=="W")
        if monotonic()>=deadline:
            return None,"time"
    for move in sorted(menu,key=lambda m:(m not in direct,m)):
        witnesses=[]
        for board,ledger in histories:
            if monotonic()>=deadline:
                return None,"time"
            witness=search_world(board,move,ledger,oracle)
            if witness is None:
                break
            witnesses.append(witness)
        if len(witnesses)==len(histories):
            policy=shared_plan(witnesses)
            if policy and monotonic()<deadline:
                horizon,replies=policy
                return dict(move=move,horizon=horizon,replies=[[a,b,m] for (a,b),m in replies.items()]),"proved"
    return None,"time" if monotonic()>=deadline else "no proof"
