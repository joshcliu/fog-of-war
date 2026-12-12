"""Capped real-history safety/availability; all scores remain diagnostic."""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_reachability.local import locked_job, save, sha


def read(path): return json.loads(Path(path).read_text())


def lineage(replay, rows, side):
    """Independent referee reconstruction of every reused root's ancestry."""
    import chess
    from referee import FowBoard, fow_moves, observation
    from benchmarks.misty_blueprint_summary.summary import canonical_move, position_key
    frames = replay['frames']; color = side == 'white'; verified = 0
    for row in rows:
        report = row['rootReuse']
        if not report.get('applied'):
            assert 'rootReuseProof' not in row
            continue
        proof = row['rootReuseProof']; ply = row['ply']; origin = ply-2
        # Only player's private wire and their own recorded moves enter this
        # reconstruction. frames[*].fen and the opponent's move are unused.
        expected = []
        for p in range(origin+1):
            own = frames[p]['move'] if p > 0 and (p-1) % 2 == (0 if color else 1) else None
            expected.append([own, frames[p][side]])
        assert proof['prefix'] == expected
        assert proof['action'] == frames[ply-1]['move']
        accepted = set()
        for path in proof['paths']:
            b = FowBoard(path['root'])
            assert observation(b, color) == frames[origin][side]
            own = chess.Move.from_uci(proof['action'])
            assert own in fow_moves(b); b.push(own)
            if observation(b, color) != frames[ply-1][side]: continue
            reply = canonical_move(chess.Move.from_uci(path['reply']), b)
            assert reply in fow_moves(b); b.push(reply)
            assert position_key(b.fen(en_passant='xfen')) == position_key(path['fen'])
            if observation(b, color) != frames[ply][side]: continue
            accepted.add(path['fen'])
        assert set(report['carried']) <= accepted
        assert row['roots'] == report['proposedRoots']
        assert row['roots'][:16] == report['freshRoots'][:16]
        assert len(row['roots']) == len(set(row['roots'])) == 32
        assert 1 <= len(report['carried']) <= 16
        verified += len(report['carried'])
    return verified


def wire(plan, spec, out):
    from referee import run_match
    from benchmarks.misty_tree_capacity.safety import audit
    manifest = read(ROOT/plan['manifest']); paths = [out/'candidate.jsonl', out/'parent.jsonl']; commands = []
    for i, (arm, path) in enumerate(zip(('reuse', 'parent'), paths)):
        commands.append([manifest['pythonPath'], str(ROOT/'benchmarks/misty_root_reuse/local_wire.py'),
            '--arm', arm, '--bounded', '--king-guard', '--deadline-contract', '--seed', str(spec['seed']+1000000*i),
            '--stockfish', manifest['stockfish'], '--metrics', str(path)])
    ordered = commands if spec['color'] == 'white' else commands[::-1]
    save(out/'commands.json', ordered); start = time.monotonic()
    replay = run_match(*ordered, base=spec['base'], increment=spec['increment'], max_plies=spec['maxPlies'],
        white_name='Root reuse' if spec['color']=='white' else 'Mac Idle Budget',
        black_name='Root reuse' if spec['color']=='black' else 'Mac Idle Budget')
    save(out/'replay.json', replay)
    rows = [[json.loads(s) for s in p.read_text().splitlines()] if p.exists() else [] for p in paths]
    sides = [spec['color'], 'black' if spec['color']=='white' else 'white']
    result = replay['result']
    score = None if result=='*' else .5 if result=='1/2-1/2' else float(result==('1-0' if spec['color']=='white' else '0-1'))
    summary = dict(seed=spec['seed'], color=spec['color'], stage=spec['stage'], result=result, score=score,
        reason=replay['reason'], failure=replay.get('failedSide'), plies=len(replay['frames'])-1,
        seconds=time.monotonic()-start, strengthEvidence=False)
    save(out/'summary.json', summary)
    checked = dict(passed=False, errors=[], summary=summary)
    try:
        startup = audit(replay, dict(zip(sides, rows)), dict.fromkeys(sides, 8192), spec)
        for i, group in enumerate(rows):
            assert group
            for row in group:
                assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
                assert row['virtualBytes'] == 0 and len(row['roots']) <= 32
                if i == 0:
                    assert 'rootReuse' in row and row['rootReuse']['overheadSeconds'] <= .035
                else: assert 'rootReuse' not in row
        proven = lineage(replay, rows[0], sides[0])
        applied = [r for r in rows[0] if r['rootReuse'].get('applied')]
        interrupted = [r for r in rows[0] if r['searchInterrupted']]
        checked.update(passed=True, startup=startup, decisions=[len(g) for g in rows],
            emergencies=[sum(r['source']=='emergency' for r in g) for g in rows],
            candidate32RootDecisions=sum(len(r['roots'])==32 for r in rows[0]),
            appliedDecisions=len(applied), independentlyVerifiedCarriedRoots=proven,
            interruptedDecisions=len(interrupted),
            completedCapturesOnInterruptedTurns=sum(bool(r['rootReuse']['captures']) for r in interrupted),
            maxOverheadSeconds=max(r['rootReuse']['overheadSeconds'] for r in rows[0]),
            ordinaryPrivateHistory=True, rerooted=False, strengthEvidence=False)
    except (AssertionError, KeyError, ValueError, TypeError) as exc:
        checked['errors'].append(repr(exc))
    save(out/'audit.json', checked)
    if not checked['passed']: raise AssertionError('Preserved wire failure: '+repr(checked['errors']))
    return checked


def main():
    p = argparse.ArgumentParser(); p.add_argument('--plan', type=Path, required=True)
    p.add_argument('--index', type=int); p.add_argument('--output', type=Path)
    a = p.parse_args(); plan = read(a.plan)
    if a.index is not None:
        save(a.output/'result.json', wire(plan, plan['games'][a.index], a.output)); return
    with locked_job(a.plan) as job:
        gate = read(ROOT/plan['mechanismGate'])
        assert gate['integrityPassed'] and gate['mechanismPassed'] and gate['cancellationParityPassed']
        games = []
        for i, spec in enumerate(plan['games']):
            label = f"{spec['stage']}-{spec['seed']}-{spec['color']}"
            folder = job.run(label, [job.runtime['pythonPath'], __file__, '--plan', a.plan.resolve(),
                '--index', i, '--output', job.out/label], spec['wallSeconds'])
            result = read(folder/'result.json'); assert result['passed']; games.append(dict(spec=spec,result=result))
            job.record(completedGames=len(games)); print(json.dumps(dict(spec=spec, result=result)), flush=True)
        normal = [g['result'] for g in games if g['spec']['stage']=='normal']
        checks = dict(allEight=len(games)==8,
            enoughNormal32RootDecisions=sum(g['candidate32RootDecisions'] for g in normal)>=40,
            enoughNormalApplications=sum(g['appliedDecisions'] for g in normal)>=10,
            applicationInTwoNormalGames=sum(g['appliedDecisions']>0 for g in normal)>=2,
            completedCapturesUnderInterruption=sum(g['completedCapturesOnInterruptedTurns'] for g in normal)>0)
        save(job.out/'gate.json', dict(passed=all(checks.values()), checks=checks, games=games,
            sourcePins=len(plan['hashes']), protocolSha256=sha(a.plan), strengthEvidence=False,
            linuxValidated=False, next='Passing safety permits a separate preregistered24-game Mac screen; no automatic games or promotion.'))
        job.record(safetyGatePassed=all(checks.values()))


if __name__=='__main__': main()
