"""Look for a legal survival move on the actual board after sealing reset signatures."""
import gzip
import json
import sys
from collections import Counter
from pathlib import Path

root = Path('/mnt/md0/jcliu/fow-arena-route')
sys.path.insert(0, str(root/'src'))
import referee


def grade(hits):
    base = root/'runs/rc12c-white-belief-confirmation-20261201-v1/field/v10-rc19'
    out = []
    for name, decision, n, ordinary, last, mean in hits:
        color = name.rsplit('-', 1)[1]
        game = json.loads(gzip.decompress((base/'games'/(name+'.json.gz')).read_bytes()))
        frames = game['frames']
        index = (decision-1)*2 + int(color == 'black')
        board = referee.FowBoard()
        keys = Counter()
        for frame in frames[1:index+1]:
            keys[referee.position_key(board)] += 1
            board.push(referee.chess.Move.from_uci(frame['move']))
        keys[referee.position_key(board)] += 1
        if referee.make_frame(board, frames[index]['clocks'], frames[index]['move']) != frames[index]:
            raise ValueError(('referee replay mismatch', name, decision))
        legal = list(referee.fow_moves(board))
        safe = []
        for move in legal:
            board.push(move)
            key = referee.position_key(board)
            keys[key] += 1
            outcome = referee.outcome(board, keys)
            if outcome != (('0-1' if color == 'white' else '1-0'), 'King capturable'):
                safe.append(move.uci())
            keys[key] -= 1
            board.pop()
        played = frames[index+1]['move']
        out.append(dict(name=name, decision=decision, legal=len(legal), denominator=n,
                        survivedOneMove=safe, played=played, pliesLeft=len(frames)-1-index))
    return out


if __name__ == '__main__':
    print(json.dumps(grade(json.loads(sys.argv[1]))))
