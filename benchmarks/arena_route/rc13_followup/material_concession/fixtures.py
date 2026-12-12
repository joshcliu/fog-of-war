"""Independent minimal positions for the private warning and retrospective capture grader."""
from collections import Counter
import json
from exchange import chess, referee, forecast_grade, PrivateView


def view(board, hidden=()):
    squares = [p.symbol() if (p := board.piece_at(s)) else '-' for s in chess.SQUARES]
    for name in hidden:
        squares[chess.parse_square(name)] = '?'
    return PrivateView(''.join(squares), board.turn)


def main():
    board = referee.FowBoard('7k/6b1/8/8/3R4/8/K7/8 w - - 0 1')
    move = chess.Move.from_uci('a2b1')
    assert view(board).warnings(move) == {'g7d4': 5}
    assert not view(board, ['g7']).warnings(move)
    assert not view(board, ['e5']).warnings(move)
    seen = Counter([referee.position_key(board)])
    fen, counts = board.fen(), seen.copy()
    grade = forecast_grade(board, seen, move)
    assert not grade['clears'] and grade['refutation'] == 'g7d4'
    assert forecast_grade(board, seen, chess.Move.from_uci('d4d3'))['clears']
    assert board.fen() == fen and seen == counts
    board.push(move)
    seen[referee.position_key(board)] = 2
    board.pop()
    assert forecast_grade(board, seen, move)['terminal'] == ('1/2-1/2', 'Threefold repetition')
    board.set_piece_at(chess.D1, chess.Piece(chess.ROOK, True))
    assert not view(board).warnings(move)
    board.set_piece_at(chess.D4, chess.Piece(chess.QUEEN, True))
    assert view(board).warnings(move) == {'g7d4': 6}
    castle = referee.FowBoard('k4r2/8/8/8/8/8/8/4K2R w K - 0 1')
    # The king on g1 can recapture a rook that takes the castled rook on f1.
    assert view(castle).warnings(chess.Move.from_uci('e1g1')) == {}
    ep = referee.FowBoard('7k/8/8/3pP3/8/8/8/K7 w - d6 0 2')
    assert view(ep).warnings(chess.Move.from_uci('e5d6')) == {}
    exposed = referee.FowBoard('r6k/8/8/8/8/8/R7/K7 w - - 0 1')
    assert forecast_grade(exposed, Counter(), chess.Move.from_uci('a2b2'))['hangsKing']
    print(json.dumps(dict(passed=True, fixtures=['known bishop ray', 'hidden origin', 'hidden blocker',
        'refuting capture', 'safe withdrawal', 'state restoration', 'third occurrence', 'recapture credit',
        'queen net loss', 'castled rook defended', 'en passant', 'exposing own king'])))


if __name__ == '__main__':
    main()
