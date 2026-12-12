"""Passive incremental audit of closed league batches; no model or engine calls."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.selfplay_foundation.audit_league import audit_collection
from benchmarks.selfplay_foundation.audit_training import loss_evidence
from referee import FowBoard
import chess


def read(path): return json.loads(path.read_text())
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()


def batch_details(collection):
    counts = Counter(); probabilities = []; examples = {}; opening = {True: Counter(), False: Counter()}
    for game in collection['games']:
        score = game['learnerPoints']; label = {0.: 'loss', .5: 'draw', 1.: 'win'}[score]
        counts[label] += 1
        side = game['learnerWhite']; rows = game['learnerDecisions']
        opening[side][rows[0]['move']] += 1
        probabilities.extend(math.exp(r['logprob']) for r in rows)
        evidence = None
        if score == 0 and game['terminal'][1] == 'King capturable':
            board = FowBoard()
            for uci in game['moves'][:-1]: board.push(chess.Move.from_uci(uci))
            move = chess.Move.from_uci(game['moves'][-1]); after = board.copy(stack=False); after.push(move)
            assert board.turn == side
            evidence = loss_evidence(board, move, after, side)
            counts['lossWithVisibleCaptor'] += bool(evidence['captorVisibleBeforeDecision'])
            counts['lossWithPrivatelyCertifiedDanger'] += bool(evidence['attackCertifiedByPrivateViewAfterOwnMove'])
            counts['lossWithTruthEscape'] += bool(evidence['postDecisionTruthKingSafeAlternatives'])
        # Predetermined first occurrence of each outcome per batch, not a best/worst search.
        if label not in examples:
            examples[label] = dict(seed=game['seed'], learnerWhite=side, opponent=game['opponent'],
                moves=game['moves'], lastOwnDecision=rows[-1], lastMoveEvidence=evidence)
    return dict(outcomes=dict(counts), meanPlies=statistics.mean(g['ply'] for g in collection['games']),
        chosenProbabilityMean=statistics.mean(probabilities),
        chosenProbabilityAbove99Count=sum(p > .99 for p in probabilities),
        openings={'white': dict(opening[True]), 'black': dict(opening[False])}, examples=examples)


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True); parser.add_argument('--prior', type=Path)
    args = parser.parse_args(); plan = read(args.plan); folder = ROOT / plan['output']; progress = read(folder / 'progress.json')
    assert sha(folder / 'protocol.json') == sha(args.plan)
    for filename, digest in plan['hashes'].items(): assert sha(ROOT / filename) == digest, filename
    cached = {}; prior = read(args.prior) if args.prior else None
    if prior:
        assert prior['passed'] and prior['planSha256'] == sha(args.plan) and prior['auditorSha256'] == sha(Path(__file__))
        for row in prior['runs']:
            for batch in row['batches']:
                assert all(sha(ROOT / p) == h for p, h in batch['evidenceHashes'].items())
                cached[row['id'], batch['index']] = batch
    gate = read(folder / 'gate.json') if (folder / 'gate.json').exists() else {}
    output = dict(checkedAt=datetime.now(timezone.utc).isoformat(), partial=not gate.get('passed', False),
        planSha256=sha(args.plan), auditorSha256=sha(Path(__file__)), sourcePinsVerified=len(plan['hashes']),
        engineCalls=0, policyCalls=0, strengthEvidence=False, runs=[],
        previousAuditSha256=sha(args.prior) if args.prior else None,
        interpretation='Changing self-play opponents and chosen-action probabilities do not establish strength or calibrated confidence. Truth-only escape alternatives are not guaranteed knowable privately.')
    for row in progress['runs']:
        spec = next(s for s in plan['runs'] if s['id'] == row['id'])
        digest = spec['warmStart']['stateDigest']; n = 0; games = 0; batches = []
        pool = {s['id']: s['stateDigest'] for s in spec['initialSnapshots']}
        for i in range(1, row['updates'] + 1):
            path = folder / row['id'] / f'batch-{i:05d}'
            pool.update({f"continuation-{s['decisions']}": s['stateDigest'] for s in row['checkpoints'] if s['decisions'] <= n})
            if (row['id'], i) in cached:
                result = cached[row['id'], i]; assert result['beforeDigest'] == digest
            else:
                request, collection, update = [read(path / name) for name in ('request.json', 'collection.json', 'update.json')]
                assert [s['seed'] for s in request['matches']] == list(range(spec['gameSeedStart'] + (i-1)*64, spec['gameSeedStart'] + i*64))
                assert digest == request['behaviorDigest'] == collection['behaviorDigest'] == update['beforeDigest']
                assert sum(s['opponent'] != 'current' for s in request['matches']) == 2 * spec['pastPairs']
                for label in {s['opponent'] for s in request['matches']}:
                    assert sum(s['opponent'] == label and s['learnerWhite'] for s in request['matches']) == sum(
                        s['opponent'] == label and not s['learnerWhite'] for s in request['matches'])
                expected = {k: digest if k == 'current' else pool[k] for k in collection['opponentDigests']}
                audit = audit_collection(collection, request['matches'], digest, expected)
                assert update['decisions'] == collection['learnerDecisions'] == update['behaviorAudit']['decisions']
                assert update['optimizerSteps'] > 0 and update['afterDigest'] != digest
                for mini in update['minibatches']: assert all(math.isfinite(v) for v in mini.values() if isinstance(v, float))
                applied = [m for m in update['minibatches'] if m['applied']]
                result = dict(index=i, beforeDigest=digest, afterDigest=update['afterDigest'],
                    games=audit['games'], decisions=audit['privateDecisions'], trainingPoints=audit['points'],
                    collectionSeconds=collection['elapsedSeconds'], updateSeconds=update['seconds'],
                    optimizerSteps=update['optimizerSteps'], klStopped=update['klStopped'],
                    minibatchMeans={k: statistics.mean(m[k] for m in applied) for k in ('loss', 'entropy', 'approximateKl', 'clipFraction', 'gradientNorm')},
                    evidenceHashes={str((path / name).relative_to(ROOT)): sha(path / name) for name in (
                        'request.json', 'collection.json', 'private-audit.json', 'update.json', 'private-histories.npz')},
                    **batch_details(collection))
            digest = result['afterDigest']; n += result['decisions']; games += result['games']; batches.append(result)
        assert n == row['decisions'] and games == row['games']
        output['runs'].append(dict(id=row['id'], updates=row['updates'], games=games, decisions=n, batches=batches,
            trainingPoints=sum(b['trainingPoints'] for b in batches), targetReached=row.get('targetReached', False)))
    output['passed'] = True
    with args.output.open('x') as f: json.dump(output, f, indent=2); f.write('\n')
    print(json.dumps(dict(passed=True, runs=[{k: v for k, v in row.items() if k != 'batches'} for row in output['runs']], strengthEvidence=False)))


if __name__ == '__main__': main()
