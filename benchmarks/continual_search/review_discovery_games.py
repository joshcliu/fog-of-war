"""Offline accounting of closed full games; never invokes a playing engine.

Run after fetching a terminal study. Failures remain in the score table. Raw
replays are reconstructed independently of the worker's passive audit.
"""
import argparse
from collections import Counter, defaultdict
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]


def read(p):
    return json.loads(Path(p).read_text())


def sha(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def lines(p):
    return [json.loads(s) for s in p.read_text().splitlines()] if p.exists() else []


def inspect_game(folder, spec, phase, plan, native_hashes):
    import chess
    from referee import FowBoard, fow_moves, observation, outcome, position_key
    game = folder / 'game'
    execution = read(folder / 'execution.json')
    if not (game / 'summary.json').exists():
        return dict(id=spec['id'], stage=phase, opponent=spec['opponent'],
                    incomplete=True, execution=execution,
                    stderr=(folder / 'stderr.txt').read_text()[-4000:])
    summary = read(game / 'summary.json')
    replay = read(game / 'replay.json')
    assert read(game / 'spec.json') == spec
    assert all(summary[k] == v for k, v in spec.items())
    assert summary['plies'] == len(replay['frames']) - 1
    assert summary['result'] == replay['result']
    score = (.5 if replay['result'] == '1/2-1/2' else
             float(replay['result'] == ('1-0' if spec['white'] else '0-1')))
    assert summary['score'] == score
    frames = replay['frames']; board = FowBoard(); boards = []
    for ply, frame in enumerate(frames):
        if ply:
            move = chess.Move.from_uci(frame['move'])
            assert move in fow_moves(board)
            board.push(move)
        assert frame['ply'] == ply
        assert frame['board'] == ''.join(board.piece_at(q).symbol() if board.piece_at(q) else '-' for q in range(64))
        assert frame['white'] == observation(board, True)
        assert frame['black'] == observation(board, False)
        boards.append(board.copy())
    if not summary['failure'] and replay['reason'] != 'Move limit reached':
        assert outcome(board, Counter(position_key(b) for b in boards)) == (replay['result'], replay['reason'])
    details = {}
    for name in ('candidate', 'opponent'):
        side = spec['white'] if name == 'candidate' else not spec['white']
        index = 0 if side else 1
        all_rows = lines(game / (name + '-metrics.jsonl'))
        rows = [r for r in all_rows if 'move' in r]
        errors = [r for r in all_rows if 'exception' in r]
        turns = list(range(index, len(frames)-1, 2))
        assert len(rows) >= len(turns)
        accepted = rows[:len(turns)]
        new_arch = name == 'candidate' or spec['opponent'] == 'random'
        previous_ply = None
        for row, ply in zip(accepted, turns):
            assert row['move'] == frames[ply+1]['move'] and row['ply'] == ply
            clock = frames[ply]['clocks'][index]
            assert math.isclose(row['inputClockSeconds'], clock, abs_tol=2e-6)
            if new_arch:
                first = 0 if previous_ply is None else previous_ply + 1
                assert row['privateInputs'] == [observation(boards[t], side) for t in range(first, ply+1)]
                assert row['directed'] == (name == 'candidate')
                previous_ply = ply
                allowance = min(max(0., clock-min(.25, .1*clock)), min(5., .8*plan['incrementSeconds']+max(0., clock-10.)/50.))
                assert math.isclose(row['budgetSeconds'], allowance, abs_tol=2e-6)
                assert row['seconds'] <= allowance+plan['maxOvershootSeconds']
                s = row['search']
                if row['source'] != 'emergency':
                    policy = s['policy']
                    assert set(policy) == {m.uci() for m in fow_moves(boards[ply])}
                    assert math.isclose(sum(policy.values()), 1., abs_tol=1e-10)
                    assert row['move'] == min(policy, key=lambda m: (-policy[m], m))
        starts = lines(game / (name + '-metrics.startup.jsonl'))
        if new_arch and starts:
            identities = [r for r in starts if 'nativeSha256' in r]
            assert len(identities) == 1
            assert identities[0]['nativeSha256'] in native_hashes
            assert identities[0]['directed'] == (name == 'candidate')
            assert identities[0]['seed'] == spec['seed'] + (0 if name == 'candidate' else 1000000)
        searches = [r['search'] for r in accepted if r.get('search')]
        details[name] = dict(decisions=len(accepted), extraDecisionRows=len(rows)-len(accepted), exceptions=errors,
            sources=dict(Counter(r['source'] for r in accepted)), emptyBelief=sum(r['currentWorlds']==0 for r in accepted),
            coldReasons=dict(Counter(str(s.get('coldReason')) for s in searches)) if new_arch else None,
            historyReuse=sum(s.get('coldReason') is None for s in searches) if new_arch else None,
            expandedReuse=sum(s.get('carriedExpanded', 0)>0 for s in searches),
            nearCapacity=sum(s.get('nodes', 0)>=32000 for s in searches),
            zeroEntranceReadouts=sum(s.get('zeroEntranceReadouts', 0) for s in searches),
            medianIterations=statistics.median([s.get('iterations', 0) for s in searches]) if searches else None,
            maxTransferSeconds=max((s.get('transferSeconds', 0) for s in searches), default=0),
            startupReadySeconds=next((r['seconds'] for r in starts if r.get('stage')=='ready'), None))
    if not summary['failure'] and replay['reason']!='Move limit reached':
        from benchmarks.continual_search.discovery_game_audit import audit
        metrics={('white' if spec['white'] else 'black'):lines(game/'candidate-metrics.jsonl'),
                 ('black' if spec['white'] else 'white'):lines(game/'opponent-metrics.jsonl')}
        audit(replay,metrics,spec,plan)
    worker_audit = read(game/'audit.json') if (game/'audit.json').exists() else None
    return dict(**summary, execution=execution, workerAuditPassed=bool(worker_audit and worker_audit['passed']),
                auditFailure=read(game/'audit-failure.json') if (game/'audit-failure.json').exists() else None,
                replaySha256=sha(game/'replay.json'), details=details)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument('--plan', type=Path, required=True)
    ap.add_argument('--output', type=Path, required=True); args = ap.parse_args()
    p = read(args.plan); out = ROOT/p['output']; terminal = read(out/'terminal.json')
    assert read(out/'protocol.json') == p
    frozen = read(out/'frozen-manifest.json'); before = read(out/'inputs-before.json')
    assert before == read(out/'inputs-after.json') == frozen['hashes']
    assert frozen['protocolSha256'] == sha(args.plan)
    assert {k:sha(ROOT/k) for k in p['hashes']} == p['hashes']
    assert all(before[k] == v for k,v in p['hashes'].items())
    job = next(j for j in read(ROOT/'results/remote-status.json')['jobs'] if j['id']==p['id'])
    assert job['status'] in ('completed', 'failed') and not job['processPresent']
    native = set(frozen['qualifiedNativeSha256s'].values())
    games = []; unstarted = []
    for phase in ('safety', 'screen'):
        for spec in p[phase]:
            folder = out/spec['id']
            if (folder/'execution.json').exists():
                games.append(inspect_game(folder, spec, phase, p, native))
            else:
                assert not folder.exists(), 'Started attempt lacks terminal execution record'
                unstarted.append(spec['id'])
    group = defaultdict(list)
    for g in games:
        group[g['stage']+'/'+g['opponent']].append(g)
    scores = {}
    for label, rows in group.items():
        closed = [g for g in rows if not g.get('incomplete')]
        scores[label] = dict(attempts=len(rows), completed=len(closed), points=sum(g['score'] for g in closed),
            wins=sum(g['score']==1 for g in closed), draws=sum(g['score']==.5 for g in closed),
            losses=sum(g['score']==0 for g in closed), forfeits=sum(bool(g['failure']) for g in closed),
            auditFailures=sum(not g['workerAuditPassed'] for g in closed))
    clean = not terminal['failed'] and not unstarted and all(g.get('workerAuditPassed') for g in games)
    qualified = clean and all(scores['screen/'+op]['points']>=p['minimumPoints'] for op in ('random', 'fogitos-v5'))
    if (out/'gate.json').exists():
        gate = read(out/'gate.json'); assert gate['advanced'] == qualified
    else:
        assert terminal['failed']
    report = dict(artifactAuditPassed=True, studyGatePassed=qualified, clean=clean,
        reviewedAt=datetime.now(timezone.utc).isoformat(), job=job, sourcePins=len(p['hashes']),
        frozenHashes=len(before), unchangedTerminalHashes=True, scores=scores, games=games,
        unstarted=unstarted, defaultChanged=False, arenaUpload=False,
        limitations=['Safety scores are separate from strength screens.',
                     'Remote binary identity uses recorded hashes; local source pins independently hashed.',
                     'Parallel resource profile is not a claim of arena-equivalent CPU speed.'])
    with args.output.open('x') as f:
        json.dump(report, f, indent=2); f.write('\n')
    print(json.dumps({k:report[k] for k in ('artifactAuditPassed','studyGatePassed','clean','scores')}))


if __name__ == '__main__':
    main()
