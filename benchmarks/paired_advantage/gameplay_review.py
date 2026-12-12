"""Post-decision replay audit of three closed paired-advantage examples.

No engines, changed decisions, model fitting or new game execution. True boards
are used only to explain archived outcomes and verify the official referee.
"""
from collections import Counter
import gzip
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import chess
from referee import FowBoard, fow_moves, observation, outcome, position_key


def read(path):
    if path.exists():
        return json.loads(path.read_text())
    with gzip.open(str(path) + '.gz', 'rt') as f:
        return json.load(f)


def lines(path):
    stream = path.open() if path.exists() else gzip.open(str(path) + '.gz', 'rt')
    with stream:
        return [json.loads(line) for line in stream]


def placement(board):
    return ''.join(board.piece_at(s).symbol() if board.piece_at(s) else '-' for s in range(64))


def verify_frame(board, frame):
    assert len(board.move_stack) == frame['ply']
    assert placement(board) == frame['board']
    assert frame['white'] == observation(board, True) and frame['black'] == observation(board, False)
    assert frame['clocks'] == [180., 180.]


def material(board, side):
    values = {chess.PAWN: 1, chess.KNIGHT: 3, chess.BISHOP: 3, chess.ROOK: 5, chess.QUEEN: 9}
    return sum(v * (len(board.pieces(piece, side)) - len(board.pieces(piece, not side)))
               for piece, v in values.items())


def main():
    snapshot = ROOT / 'results/paired-advantage-gameplay-snapshot-2026-11-12-v1'
    manifest = read(snapshot / 'manifest.json')
    assert manifest['posthocSelected'] and manifest['allSixteenRepeatsAndBothActions']
    for name, digest in manifest['files'].items():
        assert hashlib.sha256((snapshot / name).read_bytes()).hexdigest() == digest
    base = snapshot / 'results/sketch5-paired-advantage-corpus-2026-11-12-v1'
    reviews = []
    for index in (137, 180, 191):
        folder = base / f'parent-{index}'
        parent = read(folder / 'parent.json')
        features = read(folder / 'features.json')
        board = FowBoard()
        repetitions = Counter({position_key(board): 1})
        for f in parent['frames']:
            if f['move']:
                assert outcome(board, repetitions) is None
                move = board.parse_uci(f['move'])
                assert move in fow_moves(board)
                board.push(move)
                repetitions[position_key(board)] += 1
            verify_frame(board, f)
        side = parent['side'] == 'white'
        assert board.turn == side and len(board.move_stack) == parent['ply']
        detail = parent['reply']['row']
        assert detail == parent['reply']['row']
        guard = detail['kingGuard']
        roots = [FowBoard(fen) for fen in detail['roots']]
        actions = parent['actions']
        risks = {}
        for action in actions:
            bad = 0
            for root in roots:
                b = root.copy(stack=False)
                move = b.parse_uci(action)
                assert move in fow_moves(b)
                b.push(move)
                king = b.king(side)
                bad += king is None or b.is_attacked_by(not side, king)
            risks[action] = dict(searchedRoots=len(roots), immediateLosingRoots=bad,
                                 independentGuardCounts=guard['counts'][action])
        continuations = []
        for repeat in range(16):
            for action in range(2):
                branch = base / f'rollout-{index}-{repeat}-{action}'
                frames = lines(branch / 'frames.jsonl')
                assert frames[0]['move'] == actions[action]
                b, reps = board.copy(stack=True), repetitions.copy()
                captures = []
                first_terminal = None
                for frame in frames:
                    assert outcome(b, reps) is None
                    move = b.parse_uci(frame['move'])
                    assert move in fow_moves(b)
                    target = b.piece_at(move.to_square)
                    before = observation(b, b.turn)
                    b.push(move)
                    reps[position_key(b)] += 1
                    verify_frame(b, frame)
                    if target or move.promotion:
                        captures.append(dict(ply=frame['ply'], move=move.uci(),
                            captured=target.symbol() if target else None,
                            targetVisibleBefore=before[move.to_square] != '?',
                            promoted=chess.piece_symbol(move.promotion) if move.promotion else None,
                            materialAfter=material(b, side)))
                    result = outcome(b, reps)
                    if result:
                        first_terminal = dict(ply=frame['ply'], result=result)
                assert first_terminal is not None
                score = .5 if result[0] == '1/2-1/2' else float((result[0] == '1-0') == side)
                recorded = read(branch / 'result.json')
                assert recorded['passed'] and not recorded['censored']
                assert (recorded['index'], recorded['repeat'], recorded['actionIndex']) == (index, repeat, action)
                assert recorded['result'] == result[0] and recorded['reason'] == result[1]
                king = b.king(side)
                threats = [] if king is None else [chess.square_name(s) + chess.square_name(king)
                                                   for s in b.attackers(not side, king)]
                decisions = []
                for color in ('white', 'black'):
                    path = branch / color / 'decision-details.jsonl'
                    if path.exists() or Path(str(path) + '.gz').exists():
                        decisions.extend(d['row'] for d in lines(path))
                continuations.append(dict(repeat=repeat, action=actions[action], score=score,
                    firstMoves=[f['move'] for f in frames[:8]], finalPly=frames[-1]['ply'],
                    pliesAfterIntervention=frames[-1]['ply'] - parent['ply'] - 1,
                    outcome=first_terminal, finalAttacksOnPlayerKing=threats,
                    searchDecisions=sum(d['source'] == 'search' for d in decisions),
                    emergencyDecisions=sum(d['source'] == 'emergency' for d in decisions),
                    captures=captures))
        summaries = {action: dict(points=sum(c['score'] for c in continuations if c['action'] == action),
                                  repeats=16, immediateTerminal=sum(c['pliesAfterIntervention'] == 0
                                  for c in continuations if c['action'] == action)) for action in actions}
        reviews.append(dict(index=index, side=parent['side'], ply=parent['ply'],
            private=features['private'], original=actions[0], alternative=actions[1],
            originalPolicy={a: parent['reply']['fixed']['policy'][a] for a in actions},
            originalValues={a: parent['reply']['fixed']['values'][a] for a in actions},
            completeWorlds=detail['currentWorlds'], searchedRootArrangementPresent=any(
                r.board_fen() == board.board_fen() for r in roots),
            originalGuard=dict(changed=guard['changed'], reason=guard['reason'],
                               input=guard['input'], output=guard['output'], worlds=guard['worlds']),
            risks=risks, summaries=summaries, continuations=continuations))
    result = dict(passed=True, posthoc=True, sources=str(snapshot.relative_to(ROOT)),
        sourceManifestSha256=hashlib.sha256((snapshot / 'manifest.json').read_bytes()).hexdigest(),
        inputHashes={p: hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in
                     ('benchmarks/paired_advantage/gameplay_review.py', 'vendor/mit-starter/referee.py')},
        allNinetySixContinuationsReplayed=True, privateObservationsVerified=True,
        decisionsModified=False, modelsTrained=False, closedCorpusOnly=True,
        strengthEvidence=False, cases=reviews)
    destination = ROOT / 'results/paired-advantage-gameplay-review-2026-11-12-v1.json'
    with destination.open('x') as f:
        json.dump(result, f, indent=2)
        f.write('\n')
    print(json.dumps([dict(index=r['index'], summaries=r['summaries'], risks=r['risks'],
          guard=r['originalGuard'], searchedRootArrangementPresent=r['searchedRootArrangementPresent'])
          for r in reviews], indent=2))


if __name__ == '__main__':
    main()
