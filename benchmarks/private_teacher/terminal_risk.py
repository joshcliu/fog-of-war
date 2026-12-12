"""Retrospective training-family audit of the teacher's final king exposures."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import chess
from referee import FowBoard, observation
from benchmarks.belief_value.data import read, sha
from benchmarks.compute_slot import compute_slot
from benchmarks.selfplay_foundation.danger_targets import king_danger_targets
from research.selfplay.private_tactics import certify


def final_decision(folder, spec, result):
    side = result['result'] == '0-1'
    name = 'white' if side else 'black'
    if spec['opponent'] != 'selfplay' and side != spec['teacherWhite']:
        return None
    ref = read(folder / 'referee.json')
    ply = len(ref['moves']) - 1
    private_path = folder / f'{name}-private.json'
    assert sha(private_path) == result['files'][private_path.name]
    private = read(private_path)
    decision = private['decisions'][str(ply)]
    move = decision['move']
    view = private['observations'][ply]
    legal = tuple(decision['legal'])
    truth = FowBoard(ref['frames'][ply]['fen'])
    assert truth.turn == side and move == ref['moves'][ply] and observation(truth, side) == view
    actual = king_danger_targets(truth, legal)
    chosen = legal.index(move)
    assert actual[chosen]
    certificate = certify(view, side, move, legal)
    roots = None
    with (folder / name / 'private-rpc.jsonl').open() as rpc:
        for line in rpc:
            message = json.loads(line)
            reply = message['value']
            if message['direction'] == 'output' and reply.get('ply') == ply and 'row' in reply:
                assert roots is None and reply['move'] == move and reply['row']['source'] == decision['source']
                roots = reply['row']['roots']
    assert roots is not None
    # Fractions below describe unique logged search roots. They are not posterior probabilities.
    danger = Counter()
    for fen in sorted(set(roots)):
        board = FowBoard(fen)
        assert observation(board, side) == view and board.turn == side
        for action, exposed in zip(legal, king_danger_targets(board, legal)):
            danger[action] += exposed
    count = len(set(roots))
    return dict(family=spec['family'], side=name, opponent=spec['opponent'], ply=ply,
                move=move, source=decision['source'], targetEligible=decision['targetEligible'],
                uniqueRoots=count, currentWorlds=decision['beliefSize'],
                kingAlreadyAttacked=truth.is_attacked_by(not side, truth.king(side)),
                privateCertainAttackers=list(certificate.attackers),
                truthSafeAlternatives=[a for a, risk in zip(legal, actual) if not risk],
                rootsExposingChosen=danger[move] if count else None,
                minimumExposedRoots=min(danger.values()) if count else None,
                leastExposedMoves=[a for a in legal if danger[a] == min(danger.values())] if count else [])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('collection', type=Path)
    parser.add_argument('output', type=Path)
    args = parser.parse_args()
    specs = [s for s in read(args.collection / 'protocol.json')['games'] if s['split'] == 'train']
    assert len(specs) == 384
    with compute_slot('teacher-terminal-risk-training-only'):
        rows = []
        reasons = Counter()
        for spec in specs:
            folder = args.collection / f"game-{spec['index']:04d}"
            result = read(folder / 'result.json')
            assert result['spec'] == spec and result['audit']['passed']
            reasons[result['reason']] += 1
            if result['reason'] == 'King capturable':
                row = final_decision(folder, spec, result)
                if row is not None:
                    rows.append(row)
        rooted = [r for r in rows if r['uniqueRoots']]
        counts = dict(games=len(specs), reasons=reasons, teacherKingLosses=len(rows),
                      source=Counter(r['source'] for r in rows), eligible=sum(r['targetEligible'] for r in rows),
                      truthHasEscape=sum(bool(r['truthSafeAlternatives']) for r in rows),
                      certifiedFromPrivateView=sum(bool(r['privateCertainAttackers']) for r in rows),
                      rooted=len(rooted), noRootPredictedLoss=sum(r['rootsExposingChosen'] == 0 for r in rooted),
                      lowerRiskAlternativeInRoots=sum(r['minimumExposedRoots'] < r['rootsExposingChosen'] for r in rooted))
        report = dict(counts=counts, rows=rows, scriptSha256=sha(Path(__file__)),
                      perspective='Teacher terminal king-exposure decisions from all 384 training families. '
                      'True-board alternatives and uniform counts over distinct logged roots are retrospective.')
        with args.output.open('x') as handle:
            json.dump(report, handle, indent=2)
            handle.write('\n')
        print(json.dumps(counts))


if __name__ == '__main__':
    main()
