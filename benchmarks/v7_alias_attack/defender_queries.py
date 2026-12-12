"""Measure which king-losing replies the actual v7 worker chooses at fixed work."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

from benchmarks.v7_alias_attack.local_check import ROOT, compute_slot, digest, private_turns, replay, scorer_env, write
from benchmarks.v7_target_structure.indistinguishable_moves import king_losing_defenses, referee


def defender_input(frames, seat, ply):
    # Keep only the prefix through the defender decision. The iterator uses a
    # sentinel frame to include its last turn. The sentinel supplies no input.
    side = int(seat == 'black')
    private_frames = []
    for i, frame in enumerate(frames[:ply + 1]):
        clocks = [None, None]
        clocks[side] = frame['clocks'][side]
        own_move = frame['move'] if i and (i - 1) % 2 == side else None
        private_frames.append({seat: frame[seat], 'clocks': clocks, 'move': own_move})
    private_frames.append({})
    return private_frames, list(private_turns(private_frames, seat, ply + 1))


def board_after(frames, ply):
    board = referee.FowBoard()
    for f in frames[1:ply + 1]:
        board.push(board.parse_uci(f['move']))
    return board


def run(plan):
    assert all(digest(ROOT / path) == expected for path, expected in plan['pins'].items())
    source = json.loads((ROOT / plan['tailPlan']).read_bytes())
    out = ROOT / plan['output']
    out.mkdir(exist_ok=False)
    env = scorer_env(ROOT, sys.executable) | {'FOW_PRIOR_MODEL': str(ROOT / source['model']),
        'FOGITOS_ALIAS_ATTACK': '0', 'OPENBLAS_NUM_THREADS': '1', 'OMP_NUM_THREADS': '1'}
    results = []
    for index, case in enumerate(source['cases']):
        seat = 'white' if case['side'] == 'black' else 'black'
        ply = case['ply'] + 1
        transcripts, menus, unsafe = {}, {}, {}
        for arm in ('native', 'alternative'):
            path = ROOT / source['output'] / str(index) / (arm + '.json.gz')
            with gzip.open(path, 'rt') as stream:
                frames = json.load(stream)['frames']
            private_frames, transcripts[arm] = defender_input(frames, seat, ply)
            board = board_after(frames, ply)
            menus[arm] = {m.uci() for m in referee.fow_moves(board)}
            unsafe[arm] = king_losing_defenses(board)
        same = transcripts['native'] == transcripts['alternative'] and menus['native'] == menus['alternative']
        record = dict(index=index, sameInput=same, alternative=case['alternative'],
                      legalReplies=len(menus['alternative']), newlyUnsafe=sorted(unsafe['alternative']-unsafe['native']),
                      newlySafe=sorted(unsafe['native']-unsafe['alternative']))
        if same:
            replies = Counter()
            for seed in plan['seeds']:
                rows = replay(ROOT/source['parent'], ROOT/source['stockfish'], env, seed, private_frames,
                              seat, len(transcripts['alternative']))
                assert rows[-1]['ply'] == ply and rows[-1]['move'] in menus['alternative']
                replies[rows[-1]['move']] += 1
            record.update(v7Replies=dict(replies), v7NewlyUnsafe=sum(replies[m] for m in record['newlyUnsafe']),
                          v7NewlySafe=sum(replies[m] for m in record['newlySafe']))
        write(out / f'case-{index}.json', record)
        results.append(record)
    write(out / 'result.json', {'seedsPerMatchedInput':len(plan['seeds']), 'cases':results})


if __name__ == '__main__':
    plan = json.loads(Path(sys.argv[1]).read_bytes())
    with compute_slot(plan['id']):
        run(plan)
