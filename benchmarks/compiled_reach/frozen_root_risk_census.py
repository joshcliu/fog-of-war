"""Did v5's actual search roots and its larger king scan see the same threats?"""
from collections import Counter
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard, observation, fow_moves
from benchmarks.compute_slot import compute_slot
from benchmarks.leaf_learning.closed_review import danger
from benchmarks.submission_composition.study import read, sha


def main():
    folder=ROOT/'results/sketch5-fast-material-games-2026-11-18-v1'
    plan=read(folder/'protocol.json')
    counts, cases, pins = Counter(), [], {}
    for s in plan['games']:
        if s['opponent']!='frozen' or s['stage']!='population':
            continue
        game=folder/'memory'/s['id']/'game'
        assert read(game/'audit.json')['passed'] and read(game/'opponent.launch.json')['candidate']==plan['labels']['release']
        rows=[json.loads(line) for line in (game/'opponent.jsonl').read_text().splitlines()]
        frames=read(game/'replay.json')['frames']
        for name in ('opponent.jsonl','replay.json'):
            pins[str((game/name).relative_to(ROOT))]=sha(game/name)
        board=FowBoard()
        seat=s['color']=='black'
        private_side='white' if seat else 'black'
        by_ply={r['ply']:r for r in rows}
        counts['games']+=1
        for ply,next_frame in enumerate(frames[1:]):
            move=chess.Move.from_uci(next_frame['move'])
            if board.turn==seat:
                row=by_ply[ply]
                assert row['move']==move.uci()
                scan=row.get('kingGuard') or {}
                if scan.get('completed') and row['roots']:
                    exposures=[]
                    for fen in row['roots']:
                        world=FowBoard(fen)
                        assert world.turn==seat and observation(world,seat)==frames[ply][private_side]
                        assert move in fow_moves(world)
                        exposures.append(danger(world,move,seat))
                    support,exposed=scan['counts'][move.uci()]
                    assert support==scan['worlds'] and support
                    actual=danger(board,move,seat)
                    group=('rootYes' if any(exposures) else 'rootNo')+('GuardYes' if exposed else 'GuardNo')
                    counts[group]+=1
                    counts[group+'ImmediateLoss']+=actual
                    if not any(exposures) and exposed:
                        cases.append(dict(game=s['id'],ply=ply,move=row['move'],roots=len(exposures),exposedGuard=exposed,
                            guardWorlds=support,immediateLoss=actual))
            board.push(move)
    assert counts['games']==24
    return dict(cohort=plan['id'],counts=counts,missedByRoots=cases,inputs=pins)


if __name__=='__main__':
    with compute_slot('v5 frozen root risk census'):
        result=main()
        with Path(sys.argv[1]).open('x') as f:
            json.dump(result,f,indent=2); f.write('\n')
        print(result['counts'])
