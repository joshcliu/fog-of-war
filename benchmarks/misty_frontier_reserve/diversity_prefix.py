"""Fixed-prefix support census. No candidate, altered ordering or new game."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_reachability.local import locked_job, save, sha


def read(path):
    return json.loads(Path(path).read_text())


def cells(fen):
    ranks = []
    for rank in fen.split()[0].split('/'):
        expanded = ''.join('-'*int(c) if c.isdigit() else c for c in rank)
        assert len(expanded) == 8
        ranks.append(expanded)
    assert len(ranks) == 8
    return ''.join(reversed(ranks))


def probe(plan, output):
    target = read(ROOT/plan['targetProtocol'])
    parent = ROOT/target['parentBuild']
    native = parent/'native'
    sys.path[:0] = [str(native), str(parent/'source/src'), str(ROOT/'vendor/mit-starter')]
    import chess
    import fow_rust
    from benchmarks.misty_bridge.adapter import PrivateHistory
    from benchmarks.misty_bounded.adapter import LedgerEnumerator

    assert Path(fow_rust.__file__).resolve().is_relative_to(native.resolve())
    # Explicit FEN ordering contract; no engine or hidden state required.
    initial = cells(chess.STARTING_FEN)
    assert initial[:8] == 'RNBQKBNR' and initial[-8:] == 'rnbqkbnr'
    spec = target['privateStreams'][plan['streamIndex']]
    assert sha(ROOT/spec['path']) == spec['sha256']
    data = read(ROOT/spec['path'])
    previous = read(ROOT/target['output']/'original/result.json')['cases'][plan['streamIndex']]
    expected = {t['ply']: t['fingerprint'] for t in previous['turns']}
    side = data['side'] == 'white'
    enemy = 'pnbrqk' if side else 'PNBRQK'
    enum = LedgerEnumerator(side, target['seedStart']+plan['streamIndex'], capacity=target['capacity'])
    history = PrivateHistory(side)
    rows = []
    for event in data['events'][:plan['frontierPly']+1]:
        obs = history.accept(event['observation'])
        if history.ply:
            if 'ownMove' in event:
                enum.update_own_move(chess.Move.from_uci(event['ownMove']), obs)
            else:
                enum.update_opp_move(obs)
        if 'clock' not in event:
            continue
        work = 0
        while work < target['workPerDecision'] and not enum.native.finished():
            steps = min(4096, target['workPerDecision']-work)
            done = enum.native.advance(1., steps)
            assert done == steps or enum.native.finished()
            work += done
        roots = enum.native.get_by_index(list(range(enum.native.size())))
        fingerprint = dict(endpoint=enum.native.endpoint(), digest=enum.digest,
            stats=list(enum.native.stats()), scheduling=list(enum.native.scheduling_stats()),
            rootsSha256=hashlib.sha256(json.dumps(roots).encode()).hexdigest(), work=work)
        assert fingerprint == expected[history.ply]
        started = time.monotonic()
        squares = [Counter() for _ in range(64)]
        pawn_layouts = Counter()
        for fen in roots:
            board = cells(fen)
            pawn_layouts[sum(1 << sq for sq, char in enumerate(board) if char == enemy[0])] += 1
            for sq, char in enumerate(board):
                squares[sq][char] += 1
        assert all(sum(c.values()) == len(roots) for c in squares)
        assert sum(pawn_layouts.values()) == len(roots)
        rows.append(dict(ply=history.ply, rootCount=len(roots), fingerprint=fingerprint,
            hiddenSquareOccupancies={chess.square_name(s):dict(c) for s, c in enumerate(squares)
                if history.current[s] == '?'},
            uniqueEnemyPawnLayouts=len(pawn_layouts),
            mostCommonEnemyPawnLayouts=[dict(bitboard=k, count=v) for k, v in pawn_layouts.most_common(8)],
            censusSeconds=time.monotonic()-started))
    assert history.ply == plan['frontierPly'] and len(rows) == plan['expectedDecisions']
    save(output, dict(passed=True, rows=rows, exactPrefixReproduction=True,
        newGames=0, actualHiddenBoardsUsed=False, strengthEvidence=False,
        limitation='Published output only. Pending branches are not inspected; universal occupancy does not by itself prove all retained paths were pruned. Reused selected development history.'))


def study(plan_path):
    with locked_job(plan_path) as job:
        state = read(ROOT/'results/local-jobs'/job.plan['censusId']/'state.json')
        assert state['status'] == 'completed' and state['returncode'] == 0
        prior = read(ROOT/job.plan['censusOutput']/'census/result.json')
        assert prior['passed'] and prior['complete'] and prior['matched'] == 0
        folder = job.run('prefix', [job.runtime['pythonPath'], __file__, '--plan',
            plan_path.resolve(), '--output', job.out/'prefix/result.json'], job.plan['processSeconds'])
        result = read(folder/'result.json')
        save(job.out/'gate.json', dict(passed=result['passed'], decisions=len(result['rows']),
            exactPrefixReproduction=True, newGames=0, candidateAdvanced=False,
            strengthEvidence=False, protocolSha256=sha(plan_path)))


if __name__ == '__main__':
    p = argparse.ArgumentParser()
    p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--output', type=Path)
    args = p.parse_args()
    if args.output:
        probe(read(args.plan), args.output)
    else:
        study(args.plan)
