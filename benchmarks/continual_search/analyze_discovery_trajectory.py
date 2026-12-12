"""Read-only post-decision trajectory census; never invokes a playing engine.

All closed audited games are included. A material event is selected by a fixed
rule: the first opponent capture for which net material remains at least three
pawns below its level before our preceding move, after our following move. This
is a diagnostic selection rule, not a definition of a chess blunder.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import chess
from referee import FowBoard, observation, position_key
from benchmarks.continual_search.analyze_discovery_games import exposed


def read(p):
    return json.loads(p.read_text())


def material(b, side):
    values = {1: 1, 2: 3, 3: 3, 4: 5, 5: 9, 6: 0}
    return sum((1 if p.color == side else -1) * values[p.piece_type]
               for p in b.piece_map().values())


def phase(row, name):
    return (row.get(name) or {}).get('publishedAnalysis') or {}


def inspect(game):
    replay = read(game / 'replay.json'); spec = read(game / 'spec.json')
    summary = read(game / 'summary.json'); side = spec['white']
    frames = replay['frames']; b = FowBoard(); boards = []
    for f in frames:
        if f['ply']:
            b.push_uci(f['move'])
        assert observation(b, side) == f['white' if side else 'black']
        boards.append(b.copy())
    rows = [json.loads(s) for s in (game / 'candidate-metrics.jsonl').read_text().splitlines()]
    rows = [r for r in rows if 'move' in r and r['ply'] + 1 < len(boards)]
    changes = Counter(); events = []; first_loss = None; performance = []
    for r in rows:
        ply = r['ply']; before = boards[ply]
        assert r['move'] == frames[ply + 1]['move']
        initial = phase(r, 'initialSearch'); final = phase(r, 'search')
        performance.append(dict(ply=ply, worlds=r['currentWorlds'], seconds=r['seconds'],
                                value=final.get('value'), material=material(before, side),
                                nodes=r['search'].get('nodes', 0),
                                iterations=r['search'].get('iterations', 0)))
        if initial and final:
            im = initial['selected']; fm = r['move']; changed = im != fm
            changes['comparisons'] += 1; changes['changed'] += changed
            if changed:
                ih = bool(exposed(before, im, side)); fh = bool(exposed(before, fm, side))
                changes['removedActualImmediateExposure'] += ih and not fh
                changes['introducedActualImmediateExposure'] += fh and not ih
                changes['bothActuallyExposed'] += ih and fh
                changes['neitherActuallyExposed'] += not ih and not fh
        if ply + 3 >= len(boards):
            continue
        after_own, after_reply, after_next = boards[ply + 1:ply + 4]
        opponent_capture_loss = material(after_reply, side) - material(after_own, side)
        net_after_next = material(after_next, side) - material(before, side)
        if opponent_capture_loss < 0 and net_after_next <= -3:
            reply = frames[ply + 2]['move']
            roots = final.get('roots', [])
            event = dict(ply=ply, ownMove=r['move'], opponentReply=reply,
                         nextOwnMove=frames[ply + 3]['move'],
                         materialBefore=material(before, side),
                         opponentCaptureLoss=opponent_capture_loss, netAfterNext=net_after_next,
                         opponentSourceVisible=observation(before, side)[chess.parse_square(reply[:2])] != '?',
                         trueBoardInRoots=any(position_key(FowBoard(x['fen'])) == position_key(before) for x in roots),
                         initialMove=initial.get('selected'), initialValue=initial.get('value'),
                         chosenValue=final.get('value'),
                         actionValues=final.get('actionValues'),
                         history=[f['move'] for f in frames[max(1, ply - 3):ply + 4]],
                         rootCount=len(roots), worlds=r['currentWorlds'])
            events.append(event)
            if first_loss is None:
                first_loss = event
    return dict(**summary, decisions=len(rows), refinementChanges=dict(changes),
                materialEventCount=len(events), firstMaterialEvent=first_loss,
                performance=performance, truthOnlyPostDecision=True,
                materialLossNotProofOfBlunder=True)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--study', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True); a = ap.parse_args()
    games = []
    hashes = {}
    for f in sorted(a.study.glob('*/game/summary.json')):
        game = f.parent
        if not (game / 'audit.json').exists():
            continue
        games.append(inspect(game))
        for name in ('summary.json', 'spec.json', 'replay.json', 'candidate-metrics.jsonl', 'audit.json'):
            p = game / name; hashes[str(p)] = hashlib.sha256(p.read_bytes()).hexdigest()
    groups = []
    for stage in ('safety', 'screen'):
        for opponent in ('random', 'fogitos-v5'):
            rows = [g for g in games if g['stage'] == stage and g['opponent'] == opponent]
            changes = Counter()
            for g in rows:
                changes.update(g['refinementChanges'])
            perf = [r for g in rows for r in g['performance']]
            groups.append(dict(stage=stage, opponent=opponent, games=len(rows),
                               points=sum(g['score'] for g in rows), changes=dict(changes),
                               gamesWithMaterialEvent=sum(g['firstMaterialEvent'] is not None for g in rows),
                               medianNodes=statistics.median(r['nodes'] for r in perf) if perf else None,
                               medianIterations=statistics.median(r['iterations'] for r in perf) if perf else None))
    with a.output.open('x') as f:
        json.dump(dict(groups=groups, games=games, inputHashes=hashes,
                       closedAuditedGamesOnly=True, causalStrengthClaim=False), f, indent=2)
        f.write('\n')
    print(json.dumps(groups))


if __name__ == '__main__':
    main()
