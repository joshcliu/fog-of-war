"""One team's king through a saved arena game: at each of its moves, was the king attacked, how many moves kept it, what was played."""
import json, sys
import chess
VALUE = {'p': 1, 'n': 3, 'b': 3, 'r': 5, 'q': 9}
def to_board(text, white_to_move):
    b = chess.Board(None)
    for i, c in enumerate(text):
        if c != '-': b.set_piece_at(i, chess.Piece.from_symbol(c))
    b.turn = chess.WHITE if white_to_move else chess.BLACK
    return b
g = json.load(open(sys.argv[1])); team = sys.argv[2]; start = int(sys.argv[3]) if len(sys.argv) > 3 else 0
frames = g['frames']
if isinstance(frames, str): frames = json.loads(frames)
white = g['white'] == team; me = 'white' if white else 'black'; side = chess.WHITE if white else chess.BLACK
for k in range(0 if white else 1, len(frames) - 1, 2):
    if k < start: continue
    b = to_board(frames[k]['board'], white)
    king = b.king(side)
    att = b.attackers(not side, king)
    view = frames[k][me]
    safe = 0; total = 0
    for m in b.pseudo_legal_moves:
        total += 1; b.push(m)
        kk = b.king(side)
        if kk is not None and not b.is_attacked_by(not side, kk): safe += 1
        b.pop()
    lead = sum(VALUE.get(c.lower(), 0) * (1 if c.isupper() else -1) for c in frames[k]['board']) * (1 if white else -1)
    mv = frames[k + 1]['move']
    kingmove = chess.parse_square(mv[:2]) == king
    print(f"ply {k:3d} king {chess.square_name(king)} attacked by {[chess.square_name(s) + b.piece_at(s).symbol() + ('' if view[s] != '?' else '*') for s in att]!s:22s} safe {safe:2d}/{total:2d} lead {lead:+3d} played {mv}{' (king)' if kingmove else ''}  clock {frames[k]['clocks'][0 if white else 1]:.0f}")
