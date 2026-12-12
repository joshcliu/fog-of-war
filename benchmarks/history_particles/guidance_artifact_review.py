"""Independent closed-artifact arithmetic and structural review.

No sampling or neural inference here. The original Linux independent auditor
recomputed every path's model p/q. This second review checks that evidence,
replays private histories and independently reconstructs endpoint metrics/gates.
"""
import argparse
from collections import Counter, defaultdict
import hashlib
import math
from pathlib import Path
import statistics
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.history_particles.review import FowBoard, observation, fow_moves, position_key, outcome
from benchmarks.history_particles.study import read, save, sha
import chess


def structural(private, export):
    side = private['side'] == 'white'
    observations = private['observations']
    assert export['targetPly'] == len(observations) - 1
    for generation in export['generations']:
        weights = generation.get('normalizedBeforeResampling', [])
        if weights:
            assert all(w > 0 and math.isfinite(w) for w in weights)
            assert len(weights) == generation['survivors']
            assert abs(math.fsum(weights) - 1) < 1e-9
            assert abs(1 / math.fsum(w*w for w in weights) - generation['ess']) < 1e-8
            assert all(0 <= i < len(weights) for i in generation.get('ancestors', []))
    if export['state'] != 'complete':
        assert not export['histories']
        return 0
    assert export['completedPlies'] == len(observations)-1
    assert len(export['histories']) == 64
    for row in export['histories']:
        board = FowBoard()
        counts = Counter({position_key(board): 1})
        views = {c: [observation(board, c)] for c in (True, False)}
        moves = {True: {}, False: {}}
        assert len(row['actions']) == len(observations)-1
        for ply, action in enumerate(row['actions'], 1):
            assert outcome(board, counts) is None
            move = chess.Move.from_uci(action)
            assert move in fow_moves(board)
            if board.turn == side:
                assert private['ownMoves'][str(ply)] == action
            moves[board.turn][str(ply)] = action
            board.push(move)
            counts[position_key(board)] += 1
            for color in (True, False):
                views[color].append(observation(board, color))
            assert views[side][-1] == observations[ply]
        assert views[side] == observations
        assert not private['liveEndpoint'] or outcome(board, counts) is None
        assert board.fen(en_passant='fen', promoted=True) == row['fen']
        for color, name in ((True, 'white'), (False, 'black')):
            assert row[name] == dict(side=name, observations=views[color], ownMoves=moves[color])
        assert row['pathId'] == hashlib.sha256(' '.join(row['actions']).encode()).hexdigest()
        assert all(math.isfinite(row[k]) for k in ('logTarget', 'logProposal', 'weight'))
        assert row['logTarget'] <= 0 and row['logProposal'] <= 0 and row['weight'] > 0
    assert abs(math.fsum(h['weight'] for h in export['histories']) - 1) < 1e-9
    return len(export['histories'])


def endpoint_metrics(private, export, replay, full_private):
    end = len(private['observations'])-1
    side = private['side'] == 'white'
    actual = FowBoard()
    for ply, frame in enumerate(replay['frames'][:end+1]):
        if ply:
            actual.push(chess.Move.from_uci(frame['move']))
        assert observation(actual, side) == private['observations'][ply] == frame[private['side']]
    hidden = [i for i, value in enumerate(private['observations'][-1]) if value == '?']
    records = [(FowBoard(h['fen']), h['weight']) for h in export['histories']]
    losses = dict(hiddenBrier=[], occupiedBrier=[], emptyBrier=[])
    for sq in hidden:
        p = dict.fromkeys('.pnbrqk', 0.)
        for board, weight in records:
            piece = board.piece_at(sq)
            p[piece.symbol().lower() if piece else '.'] += weight
        if not records:
            p = dict.fromkeys(p, 1/7)
        piece = actual.piece_at(sq)
        category = piece.symbol().lower() if piece else '.'
        value = math.fsum((prob-float(key == category))**2 for key, prob in p.items())
        losses['hiddenBrier'].append(value)
        losses['occupiedBrier' if piece else 'emptyBrier'].append(value)
    support = 0.
    if end+1 < len(full_private['observations']):
        for board, weight in records:
            legal = fow_moves(board)
            if board.turn == side:
                move = chess.Move.from_uci(full_private['ownMoves'][str(end+1)])
                legal = [move] if move in legal else []
            for move in legal:
                child = board.copy(stack=False)
                child.push(move)
                if observation(child, side) == full_private['observations'][end+1]:
                    support += weight
                    break
    return {**{key: statistics.mean(values) if values else None for key, values in losses.items()},
            'nextObservationSupport': support,
            'actualEndpointPresent': any(b.fen(en_passant='fen', promoted=True) == actual.fen(en_passant='fen', promoted=True) for b, _ in records)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = read(args.plan)
    out = ROOT/plan['output']
    out.mkdir(exist_ok=False)
    began = time.monotonic()
    try:
        with compute_slot(plan['id']):
            assert {p: sha(ROOT/p) for p in plan['hashes']} == plan['hashes']
            protocol = read(ROOT/plan['studyProtocol'])
            status = read(ROOT/plan['closedStatus'])
            assert not status['processPresent'] and status['state']['status'] == 'completed'
            assert status['state']['id'] == protocol['id'] and status['state']['exitCode'] == 0
            base = ROOT/protocol['output']
            assert read(base/'terminal.json')['provenancePassed']
            assert read(base/'inputs-before.json') == read(base/'inputs-after.json') == protocol['hashes']
            assert {p: sha(ROOT/p) for p in protocol['hashes']} == protocol['hashes']
            contracts = read(base/'contracts.json')
            assert contracts['passed'] and len(contracts['fixtures']) == 40
            rows = read(base/'results.json')
            by_id = {r['id']: r for r in rows}
            assert len(rows) == len(by_id) == len(protocol['jobs']) == 36
            groups = defaultdict(list)
            histories = 0
            by_ply = {}
            for job in protocol['jobs']:
                folder = ROOT/job['folder']
                private = read(folder/'query.json')
                full_private = read(ROOT/job['private'])
                assert private['observations'] == full_private['observations'][:job['ply']+1]
                replay = read(ROOT/protocol['truthReplays'][job['case']])
                summary = read(folder/'summary.json')
                row = by_id[job['id']]
                assert row['cpu'] == summary['cpu'] and row['cpu'][0] in protocol['cpus']
                exports = {}
                for budget in ('fixed', 'wall'):
                    for arm in protocol['arms']:
                        key = budget+'-'+arm
                        export = read(folder/(key+'.json'))
                        exports[key] = export
                        histories += structural(private, export)
                        result = row['runs'][key]
                        original = summary['runs'][key]
                        assert original['passed'] and result['state'] == export['state']
                        assert all(result[k] == v for k, v in original.items())
                        if export['histories']:
                            assert original['exactPrivateReplay'] and original['targetAndProposalRecomputed']
                        metrics = endpoint_metrics(private, export, replay, full_private)
                        for k, value in metrics.items():
                            assert (result[k] is None if value is None else abs(result[k]-value) < 1e-10), (key, k)
                        if budget == 'wall':
                            assert result['seconds'] <= job['seconds']+.5
                            assert result['maxSliceSeconds'] <= job['sliceSeconds']+.5
                            clean = lambda d: {k: v for k, v in d.items() if k not in ('elapsed', 'expertGuidance')}
                            assert clean(export) == clean(exports['fixed-'+arm])
                            by_ply.setdefault(str(job['ply']), {}).setdefault(arm, []).append(result)
                        groups[key].append(result)
            gate = read(base/'gate.json')
            for key, records in groups.items():
                agg = gate['aggregates'][key]
                assert agg['counts'] == dict(Counter(r['state'] for r in records), running=0)
                for metric in ('hiddenBrier', 'occupiedBrier', 'emptyBrier', 'nextObservationSupport'):
                    assert abs(agg[metric] - statistics.mean(r[metric] for r in records if r[metric] is not None)) < 1e-10
                assert agg['actualEndpoints'] == sum(r['actualEndpointPresent'] for r in records)
            control = gate['aggregates']['wall-baseline']
            for arm in protocol['arms'][1:]:
                candidate = gate['aggregates']['wall-'+arm]
                gain = 1-candidate['hiddenBrier']/control['hiddenBrier']
                passed = (candidate['counts']['complete'] >= control['counts']['complete'] and gain >= .05
                          and candidate['occupiedBrier'] <= control['occupiedBrier']
                          and candidate['emptyBrier'] <= control['emptyBrier'])
                assert gate['arms'][arm]['passed'] == passed
                assert abs(gate['arms'][arm]['hiddenBrierRelativeGain'] - gain) < 1e-10
            for role in ('proposal', 'prior'):
                assert gate[role+'DevelopmentGate'] == all(gate['arms'][role+str(i)]['passed'] for i in (1, 2))
            assert not gate['heldOutQualified'] and not gate['strengthQualified']
            strata = {ply: {arm: dict(complete=sum(r['state']=='complete' for r in records),
                hiddenBrier=statistics.mean(r['hiddenBrier'] for r in records),
                actualEndpoints=sum(r['actualEndpointPresent'] for r in records))
                for arm, records in arms.items()} for ply, arms in by_ply.items()}
            save(out/'review.json', dict(passed=True, hashesChecked=len(plan['hashes']), historiesReplayed=histories,
                originalRuntimeProbabilityAuditsPassed=True, localNeuralInference=False,
                byPly=strata, proposalDevelopmentGate=gate['proposalDevelopmentGate'],
                priorDevelopmentGate=gate['priorDevelopmentGate'], heldOutQualified=False, strengthQualified=False,
                seconds=time.monotonic()-began))
    except BaseException as error:
        save(out/'failure.json', dict(error=repr(error)))
        raise


if __name__ == '__main__':
    main()
