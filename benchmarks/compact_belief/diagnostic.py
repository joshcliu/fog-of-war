"""Independent audit: only private events enter the compiled probe."""
import json
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'benchmarks'), str(ROOT/'agent'), str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard, fow_moves, observation
from belief_preservation.diagnostic import generate
from compact_belief.audit import eligible
from sketch5_parallel import save, sha, run_logged


def run(out, plan, fd):
    report = dict(complete=False, cases=0, observations=0, solveDecisions=0,
                  evaluatedDecisions=0, authenticEvaluated=0, completions=0, errors=[],
                  strengthEvidence=False, streams=[])
    sources = []
    for seed in plan['diagnostic']['seeds']:
        replay = generate(seed, plan['diagnostic']['plies'])
        path = out/'diagnostic'/f'generated-{seed}.json';save(path, replay)
        for color in ('white', 'black'):
            sources.append((path, color, False))
    for case in plan['diagnostic']['authentic']:
        path = ROOT/case['source']
        if sha(path) != case['sha256']:
            raise ValueError('Authentic private stream changed')
        sources.append((path, case['color'], True))
    for index, (path, color, authentic) in enumerate(sources):
        data = json.loads(path.read_text());frames = data['frames']
        side = color == 'white';lines = [str(int(side))];expected = []
        if authentic:
            # Fixed endpoint rule, independent of candidate actions/results.
            available = [i for i in range(len(frames)-1) if (i%2 == 0) == side and i >= 16]
            chosen = {available[j] for j in (0, len(available)//2, len(available)-1)} if available else set()
        else:
            chosen = {p+(not side) for p in plan['diagnostic']['solvePlies']}
        board = FowBoard()
        for i, frame in enumerate(frames[:-1]):
            if i:
                board.push(chess.Move.from_uci(frame['move']))
            if observation(board, side) != frame[color]:
                raise ValueError('Independent replay disagrees with stored private view')
            lines.append('observe '+frame[color]);solve = i in chosen
            lines.append('solve' if solve else 'audit')
            expected.append((board.copy(stack=False), frame, solve))
            if board.turn == side:
                lines.append('move '+frames[i+1]['move'])
        folder = out/'diagnostic'/f'stream-{index:02d}'
        result = run_logged([out/'preflight/compact-probe', out/'candidate/reference/assets/stockfish14',
                             plan['diagnostic']['sliceSeconds']], folder, 0, slot_fd=fd,
                            input_text='\n'.join(lines)+'\n', timeout=120)
        if result['returncode']:
            raise ValueError('Compact private probe failed; preserve this attempt')
        rows = [json.loads(line) for line in (folder/'stdout.txt').read_text().splitlines()]
        if len(rows) != len(expected):
            raise ValueError('Incomplete private probe output')
        for row, (truth, frame, solve) in zip(rows, expected):
            enemy = int(truth.occupied_co[not side]);report['observations'] += 1
            if enemy.bit_count() != row['total'] or int(row['required']) & ~enemy:
                raise ValueError('True enemy total/required occupancy excluded')
            for k in range(6):
                pieces = int(truth.pieces(k+1, not side))
                if pieces & ~int(row['possible'][k]) or not row['low'][k] <= pieces.bit_count() <= row['high'][k]:
                    raise ValueError(f'True enemy piece excluded: stream{index}, ply{frame["ply"]}, kind{k}')
            if not solve:
                continue
            report['solveDecisions'] += 1
            legal = {move.uci() for move in fow_moves(truth)}
            if legal != set(row['legal']) or row['move'] not in legal:
                raise ValueError('Private legal actions differ from official referee')
            if row['compactSafeActions'] and not row['compactChosenSafe']:
                raise ValueError('Missed certified escape')
            if row['compactChosenSafe']:
                child = truth.copy(stack=False);child.push(chess.Move.from_uci(row['move']))
                king = child.king(side)
                if king is None or child.is_attacked_by(not side, king):
                    raise ValueError('Claimed immediate-safety certificate excludes a true attack')
            if row['compactSeconds'] > row['compactBudget']+.15:
                raise ValueError('Private probe backup overspent')
            done = row['compactEvaluatedOrdinary'] > 0
            if done != (row['compactMode'] == 'abstract-search'):
                raise ValueError('Incomplete policy published')
            report['evaluatedDecisions'] += done
            report['authenticEvaluated'] += done and authentic
            for fen in row['states']:
                state = FowBoard(fen)
                if state.ep_square is not None and state.piece_at(state.ep_square+(8 if side else -8)) is not None:
                    raise ValueError('Completion violates the observed double-push origin')
                if observation(state, side) != frame[color] or {m.uci() for m in fow_moves(state)} != legal:
                    raise ValueError('Completion violates exact observation/legal actions')
                occupied = int(state.occupied_co[not side])
                if occupied.bit_count() != row['total'] or int(row['required']) & ~occupied:
                    raise ValueError('Completion violates count/required occupancy')
                for k in range(6):
                    pieces = int(state.pieces(k+1, not side))
                    if pieces & ~int(row['possible'][k]) or not row['low'][k] <= pieces.bit_count() <= row['high'][k]:
                        raise ValueError('Completion violates domains/type bounds')
                report['completions'] += 1
        report['cases'] += 1
        report['streams'].append(dict(source=str(path.relative_to(ROOT)), sha256=sha(path), color=color,
                                      authentic=authentic, execution=result))
        save(out/'diagnostic-progress.json', report)
    report['complete'] = True;report['passesGate'] = eligible(report)
    save(out/'diagnostic-summary.json', report)
    print(json.dumps({k:v for k,v in report.items() if k!='streams'}), flush=True)


if __name__ == '__main__':
    run(Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text()), int(sys.argv[3]))
