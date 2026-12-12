"""Determine whether our own private view permits any guard behind an offered piece."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

from benchmarks.v7_king_offers import model, replay_review, study

chess = model.chess


def bounds(view, action, white):
    """For an ordinary move followed by enemy king capture on its destination.

    All surviving own pieces keep their squares. Delete the offered piece at
    its original square. An empty ray through the fog gives an upper bound.
    Treating fog and currently visible intervening pieces as blockers gives a
    lower bound even if the enemy king currently blocks a ray and will vacate.
    """
    assert len(view) == 64
    move = chess.Move.from_uci(action)
    piece = view[move.from_square]
    assert piece.isalpha() and piece.isupper() == white
    # A castling rook can be offered away from the king's destination.
    if piece.lower() == 'k':
        return None
    ours = chess.BaseBoard.empty()
    for sq, symbol in enumerate(view):
        if sq != move.from_square and symbol.isalpha() and symbol.isupper() == white:
            ours.set_piece_at(sq, chess.Piece.from_symbol(symbol))
    possible = set(ours.attackers(white, move.to_square))
    certain = model.census.certain_support(view, move, white)
    assert certain <= possible
    return ('certain' if certain else 'possible' if possible else 'impossible')


def run(blocks):
    report = study.OUT/f'offer-replay-review-blocks-{blocks}.json'
    data = replay_review.read(report)
    rows = []
    for game in data['games']:
        if not game['switches']:
            continue
        side = game['seat']
        folder = study.OUT/f"{game['seed']}-{side}-specialist"
        replay = folder/'game.json.gz'
        assert study.native.digest(replay) == game['replay']
        with gzip.open(replay,'rt') as stream:
            frames = json.load(stream)['frames']
        for row in game['switches']:
            before = frames[row['ply']-1][side]
            played = row['played']
            bound = bounds(before, played['move'], side == 'white')
            if bound is not None and played['offer']:
                assert not played['guarded'] or bound!='impossible'
                assert played['guarded'] or bound!='certain'
            rows.append(dict(seed=game['seed'],seat=side,ply=row['ply'],native=row['native']['move'],
                             move=played['move'],support=bound,offer=played['offer'],
                             guarded=played.get('guarded'),response=row.get('replyClass')))
    result = dict(code=study.native.digest(Path(__file__)),replays=study.native.digest(report),rows=rows,
                  bySupport=dict(Counter(str(r['support']) for r in rows)),
                  actualKingTakes=[r for r in rows if r['response']=='king take'])
    study.native.write(study.OUT/f'private-offer-support-blocks-{blocks}.json',result)
    print(json.dumps({k:v for k,v in result.items() if k!='rows'},indent=2))


if __name__=='__main__':
    run(int(sys.argv[1]))
