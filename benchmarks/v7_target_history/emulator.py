"""A small, legal-move policy for simulating the opponent from a hypothesized private history."""
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.public_policy.learning_data import encode
from benchmarks.public_policy.private_stream import Stream, chess


def partial_board(view, white):
    b = chess.Board(None)
    for i, symbol in enumerate(view):
        if symbol not in '?-':
            b.set_piece_at(i,chess.Piece.from_symbol(symbol))
    b.turn = white
    return b


def features(private):
    """All extra geometry is computed on visible or remembered pieces, weighted equally for either color."""
    _,_,basic = encode(private)
    white = private['side']=='white'
    view = private['view']
    b = partial_board(view, white)
    b.castling_rights = private['rights']
    b.ep_square = private['ep']
    memory = [a if a!='?' else m if age<=8 and m not in '-?' and m.isupper()!=white else '?'
              for a,m,age in zip(view,private['memory'],private['ages'],strict=True)]
    remembered = partial_board(memory,white)
    remembered.castling_rights=b.castling_rights
    remembered.ep_square=b.ep_square
    values = [0.,1.,3.,3.,5.,9.,0.]
    extra = []
    for i, text in enumerate(private['legal']):
        move = chess.Move.from_uci(text)
        square = move.to_square
        origin = move.from_square
        piece = b.piece_type_at(origin)
        before = b.is_attacked_by(not white,origin)
        captured = values[b.piece_type_at(square) or 0]
        if b.is_en_passant(move):
            captured = 1.
        b.push(move)
        remembered.push(move)
        after = b.is_attacked_by(not white,square)
        ours = b.king(white)
        theirs = b.king(not white)
        exposed = ours is None or b.is_attacked_by(not white,ours)
        threatens = theirs is not None and b.is_attacked_by(white,theirs)
        defended = b.is_attacked_by(white,square)
        stale = remembered.is_attacked_by(not white,square)
        early = float(private['ply']<24)
        extra.append([before,after,defended,exposed,threatens,stale and not after,
                      float(after)*values[piece]/9.,float(after)*(captured-values[piece])/9.,
                      float(before and not after)*values[piece]/9.,captured/9.*defended,
                      early*(piece in (2,3)),early*(piece==5),early*(piece==6 and not basic[i,10])])
        b.pop()
        remembered.pop()
    return np.concatenate((basic,np.asarray(extra,dtype=np.float32)),axis=1)


def probabilities(private, coefficients):
    x = features(private)
    logits=x@np.asarray(coefficients)
    exp=np.exp(logits-logits.max())
    return dict(zip(private['legal'],(.97*exp/exp.sum()+.03/len(exp)).tolist(),strict=True))


def examples(frames,side):
    stream=Stream(side)
    side_index=int(side=='black')
    for ply,frame in enumerate(frames[:-1]):
        row=stream.observe(frame[side],frame['clocks'][side_index])
        if row is None:
            continue
        action=frames[ply+1]['move']
        if ply>=4:
            yield row,action
        stream.record(action)
