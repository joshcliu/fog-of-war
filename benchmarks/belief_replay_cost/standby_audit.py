"""Post-hoc legal and one-reply audit of the existing private-view fallback."""
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'vendor/mit-starter'))
from referee import FowBoard, fow_moves, observation


def immediate_loss(board, move):
    mover = board.turn
    board.push(move)
    try:
        if board.king(board.turn) is None:
            return False
        return any(m.to_square == board.king(mover) for m in fow_moves(board))
    finally:
        board.pop()


def audit(case, binary):
    with gzip.open(ROOT/case['path'], 'rt') as f:
        frames = json.load(f)['frames']
    side = case['side']
    seat = int(side == 'black')
    wire = []
    for i, frame in enumerate(frames):
        wire.append(frame[side])
        if i%2 == seat and i+1 < len(frames):
            wire.append('move ' + frames[i+1]['move'])
    action = subprocess.check_output([binary, side, str(case['nativeSeed'])],
                                     input='\n'.join(wire)+'\n', text=True).strip()
    board = FowBoard()
    for i, frame in enumerate(frames):
        if i:
            board.push(board.parse_uci(frame['move']))
        assert observation(board, side=='white') == frame[side]
    legal = {m.uci():m for m in fow_moves(board)}
    return dict(seed=case['seed'], side=side, mode=case['mode'], move=action,
                legal=action in legal, capturable=immediate_loss(board,legal[action]) if action in legal else None,
                saferMoves=sum(not immediate_loss(board,m) for m in legal.values()), legalMoves=len(legal))


def main():
    plan = json.loads(Path(sys.argv[1]).read_text())
    out = Path(sys.argv[2])
    if out.exists():
        raise FileExistsError(out)
    with tempfile.TemporaryDirectory() as d:
        binary = Path(d)/'standby'
        subprocess.run(['c++','-std=c++17','-O2','-pthread','-I',ROOT/'native',
                        Path(__file__).with_name('standby.cpp'),'-o',binary],check=True)
        rows = [audit(c,binary) for c in plan['cases']]
        result = dict(rows=rows, binary=hashlib.sha256(binary.read_bytes()).hexdigest(),
                      source=hashlib.sha256(Path(__file__).with_name('standby.cpp').read_bytes()).hexdigest(),
                      heldOut=False, device='local', playingGames=0)
    with out.open('x') as f:
        json.dump(result,f,indent=2)
        f.write('\n')
    print([(r['seed'],r['legal'],r['capturable']) for r in rows])


if __name__=='__main__':
    main()
