"""Enumerate a conservative physical support when only the enemy king is hidden."""
import chess
from referee import FowBoard, observation, fow_moves, position_key


def resets(view, action):
    return view[action.from_square].lower()=="p" or view[action.to_square].isalpha()


def capture(view, action):
    return view[action.to_square].isalpha() or (view[action.from_square].lower()=="p"
            and (action.from_square%8)!=(action.to_square%8))


def state_key(b):
    return position_key(b)


def boards(white,view,menu,turns_since_sighting,last_square):
    enemy="k" if white else "K"
    assert enemy not in view
    template=FowBoard(None);template.turn=white
    for sq,s in enumerate(view):
        if s.isalpha():
            template.set_piece_at(sq,chess.Piece.from_symbol(s))
    ep={m.to_square for m in menu if view[m.from_square].lower()=="p" and
        view[m.to_square]=="-" and m.from_square%8!=m.to_square%8}
    assert len(ep)<=1
    template.ep_square=next(iter(ep),None)
    target=set(menu)
    result=[]
    for sq,piece in enumerate(view):
        if piece!="?" or (last_square is not None and
                chess.square_distance(sq,last_square)>turns_since_sighting+int(turns_since_sighting>0)):
            continue
        b=template.copy(stack=False)
        b.set_piece_at(sq,chess.Piece(chess.KING,not white))
        if b.is_attacked_by(white,sq):
            continue
        # Include every possible subset of surviving original castling rights.
        b.castling_rights=chess.BB_CORNERS
        possible=list(chess.scan_forward(b.clean_castling_rights()))
        for mask in range(1<<len(possible)):
            state=b.copy(stack=False)
            state.castling_rights=sum(1<<s for i,s in enumerate(possible) if mask & (1<<i))
            if observation(state,white)==view and set(fow_moves(state))==target:
                result.append(state)
    return result
