"""Passive private-view/terminal forensics of the completed certificate pilot."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import chess
from referee import FowBoard, observation
from research.selfplay.private_tactics import certify
from research.selfplay.private import PrivateStream
from benchmarks.selfplay_foundation.analyze_hidden_losses import analyze, read, sha


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--review', type=Path, required=True)
    parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    review = read(args.review); plan = read(args.plan)
    assert review['passed'] and review['counts']['games'] == 768
    assert review['planSha256'] == sha(args.plan)
    for p, digest in review['evidenceHashes'].items():
        assert sha(ROOT / p) == digest, p
    folder = ROOT / plan['output']
    groups = {}
    for spec in plan['evaluation']['neural']:
        groups[spec['id']] = []
        for block in range(len(spec['seeds']) // 64):
            source = folder / 'evaluation' / (spec['id'] + f'-block-{block}') / 'collection.json'
            for g in read(source)['games']:
                groups[spec['id']].append((g, g['learnerWhite'], g['learnerPoints'],
                                          g['learnerDecisions'], str(source.relative_to(ROOT))))
    for arm in ('control', 'certified'):
        for spec in plan['evaluation']['rules']:
            name = arm + '-' + spec['style']
            source = folder / 'evaluation' / (name + '.json')
            groups[name] = [(g, g['candidateWhite'], g['candidatePoints'],
                            g['candidateDecisions'], str(source.relative_to(ROOT)))
                           for g in read(source)['games']]
    report = dict(checkedAt=datetime.now(timezone.utc).isoformat(), passed=True,
        reviewSha256=sha(args.review), planSha256=sha(args.plan), sourceSha256=sha(__file__),
        policyCalls=0, newGames=0, modelUpdates=0, groups={},
        limitations=['Descriptive analysis, not counterfactual proof of saved games.',
            'Hidden piece lineage and safe alternatives use referee truth only after decisions.',
            'An uncertified action is not necessarily safe. No alternative has been simulated.'])
    for name, records in groups.items():
        result = analyze([row[:4] for row in records])
        counters = Counter(); examples = []
        for g, side, points, _, source in records:
            board = FowBoard(); first = None; stream = PrivateStream(side)
            for ply, uci in enumerate(g['moves']):
                view = observation(board, side)
                event = stream.observe(view)
                if board.turn == side:
                    legal = event.moves
                    certificates = {m: certify(view, side, m, legal) for m in legal}
                    rejected = [m for m, c in certificates.items() if c.certified_loss]
                    remaining = [m for m in legal if m not in rejected]
                    counters['decisions'] += 1
                    counters['someActionsCertified'] += bool(rejected)
                    counters['allActionsCertified'] += not remaining
                    counters['chosenActionCertified'] += certificates[uci].certified_loss
                    if name.startswith('certified') and remaining:
                        assert not certificates[uci].certified_loss
                    if rejected and remaining and first is None:
                        first = dict(seed=g['seed'], white=side, ply=ply, chosen=uci,
                            privateObservation=view, rejected=rejected, uncertified=remaining,
                            certifiedAttackers={m: certificates[m].attackers for m in rejected},
                            source=source, finalPoints=points, recordedMoves=g['moves'])
                    stream.record_move(uci)
                board.push(chess.Move.from_uci(uci))
            if first is not None and points == 1 and len(examples) < 2:
                examples.append(first)
        result.update(privateCertificateCounts=dict(counters), representativeWins=examples)
        report['groups'][name] = result
    assert sum(g['games'] for g in report['groups'].values()) == 768
    with args.output.open('x') as f:
        json.dump(report, f, indent=2); f.write('\n')
    print(json.dumps({k: {a: b for a, b in v.items() if a not in
        ('allLosses', 'examples', 'representativeWins', 'hiddenPreviouslySeenAttackerAges')}
        for k, v in report['groups'].items()}, indent=2))


if __name__ == '__main__':
    main()
