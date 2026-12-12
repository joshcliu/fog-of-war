"""Passive observation-partition diagnostic; no evaluator, policy, or games.

The original thesis coefficient is fixed. Historical full-set sizes are used
only for complete, never-truncated snapshots. Native expansion and the referee
audit are outside the collector timer; this is not end-to-end turn timing.
"""
import argparse
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import random
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def read(path):
    return json.loads(Path(path).read_text())


def statistics(counts, total, full_size):
    assert total > 0 and sum(counts) == total and all(n > 0 for n in counts)
    probabilities = [n/total for n in counts]
    entropy = -sum(p*math.log2(p) for p in probabilities)
    return dict(entropy=entropy, groups=len(counts), groupSizes=sorted(counts),
                geometricSampleSurvivors=total*2**(-entropy),
                arithmeticSampleSurvivors=sum(n*n for n in counts)/total,
                thesisCost=full_size*2**(-entropy)/10_000_000.)


def collect(expansions, side, king_square, full_size):
    """Consume already returned child tuples without changing native state."""
    partitions = defaultdict(list)
    for children in expansions:
        seen = set()
        for frm, to, promo, cid, terminal, value, wk, bk in children:
            if frm == king_square and frm in (4, 60) and to in (frm-4, frm+3):
                to = frm-2 if to < frm else frm+2
            action = (frm, to, promo)
            assert action not in seen
            seen.add(action)
            key = wk if side else bk
            # Keep the full native observation key, including transition metadata.
            frozen = (key[0], tuple(key[1]), *key[2:])
            partitions[action].append(frozen)
        if len(expansions) > 1:
            assert seen == set(partitions), 'Root legal actions disagree'
    assert partitions
    rows = []
    for action, keys in sorted(partitions.items()):
        assert len(keys) == len(expansions)
        rows.append(dict(action=action, **statistics(list(Counter(keys).values()), len(keys), full_size)))
    return rows


def native_view(key):
    visibility, masks = key[:2]
    assert len(masks) == 12
    view = []
    for sq in range(64):
        present = [symbol for symbol, mask in zip('PNBRQKpnbrqk', masks) if mask & (1 << sq)]
        assert len(present) <= 1
        assert not present or visibility & (1 << sq)
        view.append(present[0] if present else '-' if visibility & (1 << sq) else '?')
    return ''.join(view)


def measure(case, seed):
    import chess
    import fow_rust
    from referee import FowBoard, fow_moves, observation
    side = case['color'] == 'white'
    boards = [FowBoard(fen) for fen in case['roots']]
    assert boards and len(boards) <= 32
    assert all(b.turn == side and observation(b, side) == case['observation'] for b in boards)
    king = boards[0].king(side)
    legal = sorted(m.uci() for m in fow_moves(boards[0]))
    assert all(sorted(m.uci() for m in fow_moves(b)) == legal and b.king(side) == king for b in boards)
    state = random.Random(seed).getstate()[1]
    eng = fow_rust.EqEngine(list(state[:624]), state[624])
    roots = [eng.add_root_from_fen(fen) for fen in case['roots']]
    expansions = [eng.expand_node(root, side) for root in roots]
    before = [eng.node_fen(root) for root in roots]
    started = time.monotonic()
    result = collect(expansions, side, king, case['fullSize'])
    elapsed = time.monotonic()-started
    assert before == [eng.node_fen(root) for root in roots]
    assert len(result) == len(legal)
    oracle = defaultdict(list)
    native = defaultdict(list)
    transitions = 0
    for board, children in zip(boards, expansions):
        for frm, to, promo, cid, terminal, value, wk, bk in children:
            if frm == king and frm in (4, 60) and to in (frm-4, frm+3):
                to = frm-2 if to < frm else frm+2
            move = chess.Move(frm, to, promo or None)
            assert move.uci() in legal
            after = board.copy(); after.push(move)
            key = wk if side else bk
            expected = observation(after, side)
            assert native_view(key) == expected, 'Native and MIT private observations differ'
            actual = FowBoard(eng.node_fen(cid))
            assert actual.fen(en_passant='xfen') == after.fen(en_passant='xfen')
            action = (frm, to, promo)
            oracle[action].append(expected)
            native[action].append((key[0], tuple(key[1]), *key[2:]))
            transitions += 1
    for row in result:
        action = tuple(row['action']); views = oracle[action]; keys = native[action]
        # Check equivalence classes, not merely equal entropy/count histograms.
        for i in range(len(views)):
            for j in range(i):
                assert (views[i] == views[j]) == (keys[i] == keys[j]), 'Native key leaks or omits information'
        expected = statistics(list(Counter(views).values()), len(views), case['fullSize'])
        assert all(row[k] == v for k, v in expected.items())
        row['move'] = chess.Move(*action[:2], action[2] or None).uci()
    costs = [r['thesisCost'] for r in result]
    assert elapsed <= .020, 'Passive collector exceeds registered20ms limit'
    return dict(passed=True, id=case['id'], side=case['color'], ply=case.get('ply'),
                fullSize=case['fullSize'], sampledRoots=len(boards), actions=result,
                costSpread=max(costs)-min(costs), collectorSeconds=elapsed,
                nativeRefereeTransitions=transitions, nativePartitionMatches=True,
                readOnlyRootState=True, fullTurnParityTested=False,
                newGames=0, strengthEvidence=False)


def prepare(plan, out):
    files, excluded = [], []
    for stream in plan['streams']:
        rows = [json.loads(line) for line in (ROOT/stream['metrics']).read_text().splitlines()]
        eligible = [r for r in rows if r['source'] == 'search' and r['enumerationComplete']
                    and not r['truncated'] and r['currentWorlds'] >= 2 and 2 <= len(r['roots']) <= 32]
        if not eligible:
            excluded.append(stream['id']); continue
        row = min(eligible, key=lambda r: (-r['currentWorlds'], r['ply']))
        events = read(ROOT/stream['replay'])['protocol']['events']
        views = [e['text'] for e in events if e['side'] == stream['color'] and e['direction'] == 'input'
                 and e['ply'] == row['ply'] and len(e['text']) == 64
                 and set(e['text']) <= set('?-PNBRQKpnbrqk')]
        assert len(views) == 1 and row['error'] is None
        assert len(row['roots']) == len(set(row['roots'])) <= row['currentWorlds']
        case = dict(id=stream['id'], color=stream['color'], ply=row['ply'],
                    fullSize=row['currentWorlds'], roots=row['roots'], observation=views[0],
                    privateInputsOnly=True, sourceMetrics=stream['metrics'],
                    complete=True, previouslyTruncated=False)
        path = out/'private'/(stream['id']+'.json'); path.parent.mkdir(exist_ok=True)
        save(path, case); files.append(dict(path=str(path.relative_to(ROOT)), sha256=sha(path)))
    save(out/'private-seal.json', dict(cases=files, excludedStreams=excluded,
         selection='Largest exact/untruncated support per stream, earliest ply tie; independent of outcome or entropy.',
         developmentOnly=True, strengthEvidence=False))


def contracts(out):
    import chess
    from referee import FowBoard, observation
    assert statistics([10], 10, 10)['entropy'] == 0
    assert abs(statistics([1]*10, 10, 10)['geometricSampleSurvivors']-1) < 1e-12
    skew = statistics([9, 1], 10, 10)
    assert abs(skew['arithmeticSampleSurvivors']-8.2) < 1e-12
    assert 7.22 < skew['geometricSampleSurvivors'] < 7.23
    fens = [chess.STARTING_FEN,
            'rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1',
            'r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1',
            'r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1',
            '4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1',
            '4k3/8/8/8/3Pp3/8/8/4K3 b - d3 0 1',
            '4k3/P7/8/8/8/8/8/4K3 w - - 0 1',
            '4k3/8/8/8/8/8/p7/4K3 b - - 0 1']
    checked = []
    for i, fen in enumerate(fens):
        board = FowBoard(fen)
        case = dict(id='contract-'+str(i), color='white' if board.turn else 'black',
                    roots=[fen], fullSize=1, observation=observation(board, board.turn))
        checked.append(measure(case, i))
    save(out/'result.json', dict(passed=True, movementCases=checked, analyticSkew=skew))


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--stage', choices=['contracts', 'prepare', 'probe'])
    parser.add_argument('--index', type=int)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args(); plan = read(args.plan)
    if args.stage == 'contracts': contracts(args.output); return
    if args.stage == 'prepare': prepare(plan, args.output); return
    if args.stage == 'probe':
        item = read(ROOT/plan['output']/'private-seal.json')['cases'][args.index]
        assert sha(ROOT/item['path']) == item['sha256']
        save(args.output/'result.json', measure(read(ROOT/item['path']), plan['seedBase']+args.index)); return
    with locked_job(args.plan) as job:
        prefix = [job.runtime['pythonPath'], __file__, '--plan', args.plan.resolve()]
        job.run('contracts', [*prefix, '--stage', 'contracts', '--output', job.out/'contracts'], 60)
        job.run('prepare', [*prefix, '--stage', 'prepare', '--output', job.out], 60)
        seal = read(job.out/'private-seal.json'); rows = []
        for i, case in enumerate(seal['cases']):
            folder = job.out/f'case-{i}'
            job.run(f'case-{i}', [*prefix, '--stage', 'probe', '--index', i, '--output', folder], 15)
            rows.append(read(folder/'result.json'))
        useful = [r['id'] for r in rows if r['costSpread'] >= plan['minimumCostSpread']]
        save(job.out/'gate.json', dict(passed=len(useful) >= plan['minimumUsefulStreams'],
             cases=len(rows), usefulStreams=useful, integrityPassed=all(r['passed'] for r in rows),
             maximumCollectorSeconds=max((r['collectorSeconds'] for r in rows), default=0),
             nativeRefereeTransitions=sum(r['nativeRefereeTransitions'] for r in rows),
             privateSealSha256=sha(job.out/'private-seal.json'), developmentOnly=True,
             gamesAuthorized=False, candidateInstalled=False, strengthEvidence=False, goalComplete=False))


if __name__ == '__main__':
    main()
