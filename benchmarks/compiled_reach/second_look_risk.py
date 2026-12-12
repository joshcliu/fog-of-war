"""Lock proposed switches on actor-private samples before scoring actual boards."""
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.checkpoint_rollouts.escape_support import exposed
from benchmarks.submission_composition.study import read, save, sha
from referee import FowBoard, fow_moves, observation


def analyze(study):
    protocol = read(study/'protocol.json')
    plan = read(ROOT/'benchmarks/plans/second-look-cross-risk-interpretation-rc1.json')
    assert protocol['id']==plan['study']
    gate = read(study/'gate.json')
    rows = []
    # A genuine alternative must reduce immediate loss on each independently
    # drawn root list. Using the runtime's complete policy protects other turns.
    for result in gate['cases']:
        if not result.get('usable'):
            continue
        index = result['index']
        folder = study/f'case-{index:02}'
        turn = read(folder/'decision.json')
        case = read(folder/'private.json')
        moves = [turn[k]['move'] for k in ('first','second')]
        scores = []
        for key in ('first','second'):
            boards = [FowBoard(fen) for fen in turn[key]['roots']]
            assert len(boards)==32
            for board in boards:
                assert observation(board,board.turn)==case['observations'][-1]
                assert all(move in {m.uci() for m in fow_moves(board)} for move in moves)
            scores.append([sum(exposed(board,m) for board in boards) for m in moves])
        switch = moves[0]!=moves[1] and all(a>b for a,b in scores)
        rows.append(dict(index=index,moves=moves,lossesBySearch=scores,switch=switch))
    save(study/'private-switches.json', rows)
    # Only label the actions after writing every decision in all families.
    effects = []
    for row in rows:
        if not row['switch']:
            continue
        index = row['index']
        spec = protocol['cases'][index]
        replay_path = ROOT/spec['folder']/'replay.json'
        assert sha(replay_path)==spec['replay']
        frames = read(replay_path)['frames']
        case = read(study/f'case-{index:02}'/'private.json')
        board = FowBoard()
        for frame in frames[1:case['ply']+1]:
            board.push_uci(frame['move'])
        assert observation(board,board.turn)==case['observations'][-1]
        effects.append(dict(index=index,actualExposed=[exposed(board,m) for m in row['moves']]))
    save(study/'switch-evidence.json', dict(usable=len(rows), switched=len(effects), effects=effects,
         applicability='Exploratory one-reply outcome on teacher-forced private positions. Full-game strength unmeasured.'))
    print(json.dumps(dict(usable=len(rows),switched=len(effects),effects=effects)))


if __name__=='__main__':
    with compute_slot('score private cross-sample moves before labeling'):
        analyze(Path(sys.argv[-1]))
