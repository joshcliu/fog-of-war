"""Compare the before/after moves of each completed guard on closed match replays."""
import json
from collections import Counter, defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.checkpoint_rollouts.escape_support import exposed
from referee import FowBoard, fow_moves, observation

STUDY = 'sketch5-compiled-reach-games-2026-11-14-rc1'


def main():
    directory = ROOT / 'results' / STUDY
    joined = {r['game']: r for r in read(ROOT / 'results/compiled-reach-match-review-rc1.json')['records']}
    effects = defaultdict(Counter)
    cases = []
    for spec in read(directory / 'protocol.json')['games']:
        if spec['stage'] != 'population':
            continue
        folder = directory / spec['id'] / 'game'
        audited = joined[spec['id']]
        assert sha(folder / 'candidate.jsonl') == audited['trace'] and sha(folder / 'replay.json') == audited['replay']
        moves = {row['ply']: row for row in map(json.loads, (folder / 'candidate.jsonl').read_text().splitlines())}
        frames = read(folder / 'replay.json')['frames']
        board = FowBoard()
        for frame, following in zip(frames, frames[1:]):
            if frame['ply'] in moves:
                row = moves[frame['ply']]
                assert frame[spec['color']] == observation(board, board.turn)
                guards = [(g['name'], g) for g in row['guards']]
                if row.get('kingGuard'):
                    guards.append(('kingGuard', row['kingGuard']))
                for name, g in guards:
                    if not g.get('completed') or g.get('input') == g.get('output'):
                        continue
                    before, after = g['input'], g['output']
                    legal = {move.uci() for move in fow_moves(board)}
                    assert {before, after} <= legal
                    old, new = exposed(board, before), exposed(board, after)
                    counts = effects[name]
                    counts['switches'] += 1
                    counts['createdImmediateLoss'] += int(new and not old)
                    counts['preventedImmediateLoss'] += int(old and not new)
                    counts['lostUnderBoth'] += int(old and new)
                    if old != new:
                        cases.append(dict(game=spec['id'], ply=frame['ply'], guard=name, before=before,
                                          after=after, oldLoss=old, newLoss=new, actual=row['move']))
            board.push_uci(following['move'])
    result = dict(games=48, groups=effects, cases=cases,
                  interpretation='Post-game one-reply counterfactual on the encountered board. Includes intermediate guard decisions. No full-game treatment effect.')
    save(ROOT / 'results/compiled-reach-guard-effects-rc1.json', result)
    print(json.dumps(effects))


if __name__ == '__main__':
    with compute_slot('audit actual one-reply effects of guard changes'):
        main()
