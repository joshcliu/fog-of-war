"""Passive audit of the completed-control diagnostic; never invokes a model."""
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
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import chess
from referee import FowBoard
from benchmarks.selfplay_foundation.audit_league import audit_collection, audit_rules
from benchmarks.selfplay_foundation.audit_training import loss_evidence


def read(p): return json.loads(Path(p).read_text())
def sha(p): return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def characterize(game, side, points, decisions):
    board = FowBoard(); last = None; index = 0
    for ply, uci in enumerate(game['moves']):
        move = chess.Move.from_uci(uci)
        if board.turn == side:
            row = decisions[index]; index += 1
            before = board.copy(stack=False); after = board.copy(stack=False); after.push(move)
            last = dict(ply=ply, move=uci,
                probability=row.get('probability', math.exp(row.get('logprob', 0))),
                evidence=loss_evidence(before, move, after, side))
        board.push(move)
    assert index == len(decisions)
    return dict(seed=game['seed'], white=side, points=points, plies=len(game['moves']),
                terminal=game['terminal'], lastOwnDecision=last)


def summarize(games):
    lost = [g for g in games if g['points'] == 0]
    return dict(games=len(games), points=sum(g['points'] for g in games),
        wins=sum(g['points'] == 1 for g in games), draws=sum(g['points'] == .5 for g in games),
        losses=len(lost), medianPlies=statistics.median(g['plies'] for g in games),
        minPlies=min(g['plies'] for g in games), maxPlies=max(g['plies'] for g in games),
        terminalReasons=dict(Counter(g['terminal'][1] for g in games)),
        lossesWithPrivatelyCertifiedFinalDanger=sum(bool(g['lastOwnDecision']['evidence'][
            'attackCertifiedByPrivateViewAfterOwnMove']) for g in lost),
        lossesWithTruthSafeAlternative=sum(bool(g['lastOwnDecision']['evidence'][
            'postDecisionTruthKingSafeAlternatives']) for g in lost),
        examples=[g for score in (0, 1, .5) for g in [x for x in games if x['points'] == score][:3]])


def main():
    parser = argparse.ArgumentParser(); parser.add_argument('--plan', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True); args = parser.parse_args()
    plan = read(args.plan); folder = ROOT / plan['output']; gate = read(folder / 'gate.json')
    assert sha(args.plan) == sha(folder / 'protocol.json')
    assert gate['passed'] and gate['integrityOnly'] and not gate['modelWeightsChanged']
    assert not gate['strengthEvidence'] and not gate['selectedModel']
    for path, digest in plan['hashes'].items(): assert sha(ROOT / path) == digest, path
    assert sha(folder / 'environment.txt') == plan['runtime']['freezeSha256']
    remote = read(ROOT / 'results/remote-status.json')
    job = next(j for j in remote['jobs'] if j['id'] == plan['id'])
    assert job['status'] == 'completed' and job['exitCode'] == 0 and not job['processPresent']
    models = {m['id']: m for m in plan['models']}
    for model in models.values(): assert sha(ROOT / model['path']) == model['sha256']
    result = dict(checkedAt=datetime.now(timezone.utc).isoformat(), planSha256=sha(args.plan),
        sourcePinsVerified=len(plan['hashes']), remoteVerifiedAt=remote['checkedAt'], job=job,
        policyCalls=0, engineCalls=0, modelUpdates=0, strengthEvidence=False, selectedModel=False,
        rules={}, headToHead={}, evidenceHashes={})
    decisions = 0; count = 0
    for name, model in models.items():
        for rule in plan['rules']:
            key = name + '-' + rule['style']; path = folder / (key + '.json'); data = read(path)
            assert data['modelDigest'] == model['stateDigest'] and data['opponent'] == rule['style']
            assert [(g['seed'], g['candidateWhite']) for g in data['games']] == [
                (seed, side) for seed in rule['seeds'] for side in (True, False)]
            audit = audit_rules(data); assert audit == read(folder / (key + '-audit.json'))
            decisions += audit['privateDecisions']; count += audit['games']
            result['rules'][key] = summarize([characterize(g, g['candidateWhite'],
                g['candidatePoints'], g['candidateDecisions']) for g in data['games']])
            result['evidenceHashes'][str(path.relative_to(ROOT))] = sha(path)
            assert data['points'] == gate['rules'][name][rule['style']]['points']
    games = []; seeds = []
    for block in range(2):
        path = folder / f'head-to-head-{block}'
        data = read(path / 'collection.json'); request = read(path / 'request.json')
        assert [r['seed'] for r in request] == plan['headToHead']['seeds'][64*block:64*(block+1)]
        assert [r['learnerWhite'] for r in request] == [True, False]*32
        assert all(r['opponent'] == 'warm' for r in request)
        audit = audit_collection(data, request, models['continued']['stateDigest'],
                                 {'warm': models['warm']['stateDigest']})
        assert audit == read(path / 'audit.json'); decisions += audit['privateDecisions']; count += audit['games']
        for g in data['games']:
            games.append(characterize(g, g['learnerWhite'], g['learnerPoints'], g['learnerDecisions']))
            seeds.append(g['seed'])
        for p in path.glob('*.json'): result['evidenceHashes'][str(p.relative_to(ROOT))] = sha(p)
    assert len(seeds) == len(set(seeds)) == 128
    points = [g['points'] for g in games]; paired = [(a+b)/2 for a,b in zip(points[::2], points[1::2])]
    # Exact distribution of empirical paired resampling, avoiding reliance on
    # the evaluator's RNG or numerical package for this independent check.
    atoms = Counter(int(p*4) for p in paired); distribution = {0: 1.}
    for _ in paired:
        following = Counter()
        for total, probability in distribution.items():
            for atom, count_atom in atoms.items():
                following[total+atom] += probability*count_atom/len(paired)
        distribution = following
    interval = []
    for quantile in (.025,.975):
        cumulative = 0.
        for total, probability in sorted(distribution.items()):
            cumulative += probability
            if cumulative >= quantile:
                interval.append(total/(4*len(paired))); break
    saved = read(folder / 'head-to-head-summary.json')
    assert saved == gate['headToHead'] and saved['pairedPoints'] == paired
    assert saved['points'] == sum(points) and saved['pointRate'] == statistics.mean(paired)
    assert len(saved['paired95PercentileInterval']) == 2
    assert all(math.isfinite(x) and 0 <= x <= 1 for x in saved['paired95PercentileInterval'])
    result['headToHead'] = dict(**summarize(games), exactPairedEmpiricalResampling95Interval=interval,
        recorded10000Bootstrap95Interval=saved['paired95PercentileInterval'],
        whitePoints=sum(g['points'] for g in games if g['white']), blackPoints=sum(g['points'] for g in games if not g['white']))
    assert count == gate['games'] == plan['expectedGames']
    result.update(passed=True, games=count, privateDecisions=decisions,
        interpretation='Fresh complete-model CPU diagnostic, one training seed. Not a valid current-versus-league comparison, arena result or historical-population strength. Truth-safe alternatives are not necessarily knowable privately.')
    with args.output.open('x') as f: json.dump(result, f, indent=2); f.write('\n')
    print(json.dumps({k:result[k] for k in ['passed','games','privateDecisions','sourcePinsVerified']}))


if __name__ == '__main__': main()
