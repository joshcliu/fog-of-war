"""Read-only independent evidence audit of a closed opponent-study window."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_v1_opponents.match import audit_protocol


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--snapshot', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    assert not args.report.exists()
    snapshot = args.snapshot.resolve()
    index = read(snapshot / 'manifest.json')
    assert index['selection'] == 'Recent closed games without outcome filtering'
    assert index['job'] == 'sketch5-misty-v1-opponents-v1'
    for name, digest in index['sha256'].items():
        assert sha(snapshot / name) == digest
    plan_path = ROOT / index['sourcePlan']
    assert sha(plan_path) == index['sourcePlanSha256']
    plan = read(plan_path)
    assert plan['id'] == index['job'] and plan['output'] == index['sourceStudy']
    manifest_path = ROOT / plan['manifest']
    assert sha(manifest_path) == plan['manifestSha256']
    manifest = read(manifest_path)
    remote = Path(manifest['source'].split('/.build/')[0])
    spec, stage = plan[index['stage']], index['stage']
    records = []
    for folder in sorted((snapshot / 'matches').iterdir()):
        game_dir = folder / 'game'
        game = read(game_dir / 'summary.json')['games'][0]
        opponent, seed, color = game['opponent'], game['seed'], game['color']
        assert opponent in plan['opponents']
        count = spec['gamesPerOpponent'] // 2
        start = plan['opponents'][opponent][stage+'SeedStart']
        assert start <= seed < start+count and color in ('black', 'white')
        assert folder.name == f'{stage}-{opponent}-{seed}-{color}'
        replay = read(game_dir / game['replay'])
        assert not replay.get('failedSide') and not game['failure']
        assert game['result'] == replay['result'] and game['reason'] == replay['reason']
        assert game['plies'] == len(replay['frames'])-1 <= spec['maxPlies']
        expected_score = .5 if replay['result'] == '1/2-1/2' else float(replay['result'] == ('1-0' if color == 'white' else '0-1'))
        assert replay['result'] in ('1/2-1/2','1-0','0-1') and game['score'] == expected_score
        execution = read(folder / 'execution.json')
        assert execution['returncode'] == 0 and not execution.get('error')
        remote_game = remote / plan['output'] / 'matches' / folder.name / 'game'
        launch = read(folder / 'command.json')
        assert launch['cpuLane'] == plan['resources']['cpuAffinity']
        assert launch['command'] == [manifest['python'], str(remote / 'benchmarks/misty_thp/launch.py'),
            '--mode', 'off', '--', manifest['python'], str(remote / 'benchmarks/misty_v1_opponents/match.py'),
            '--plan', str(remote / index['sourcePlan']), '--opponent', opponent, '--stage', stage,
            '--seed', str(seed), '--color', color, '--output', str(remote_game)]
        ids = ['candidate', opponent]
        paths = [remote_game / f'{seed}-{color}{suffix}' for suffix in ('-metrics.jsonl','-opponent-metrics.jsonl')]
        commands = []
        for i, (name, metrics) in enumerate(zip(ids, paths)):
            bot = plan['bots'][name]
            prefix = ([manifest['python'], str(remote / bot['adapter'])] if bot['kind'] == 'bounded-misty'
                      else [str(remote / bot['binary'])])
            cmd = prefix + bot['flags'] + ['--seed', str(seed+i*1000000)]
            if bot['kind'] == 'bounded-misty':
                cmd += ['--stockfish', manifest['stockfish']]
            commands.append(cmd + ['--metrics', str(metrics)])
        assert read(game_dir / 'commands.json') == (commands if color == 'white' else commands[::-1])
        sides = [color, 'white' if color == 'black' else 'black']
        rows = {s:[json.loads(line) for line in (game_dir / p.name).read_text().splitlines()]
                for s,p in zip(sides, paths)}
        assert rows[color] == game['metrics']
        kinds = {s:plan['bots'][n]['kind'] for s,n in zip(sides, ids)}
        startup = audit_protocol(replay, rows, kinds, spec)
        audit = read(game_dir / 'audit.json')
        assert audit['passed'] and not any(audit.get(k) for k in ('candidateForfeits','opponentForfeits','clockAnomalies','protocolErrors'))
        records.append(dict(opponent=opponent, seed=seed, color=color, plies=game['plies'], initialization=startup,
            candidateDecisions=len(rows[color]), opponentDecisions=len(rows[sides[1]]),
            candidateEmergencyDecisions=sum(r['source']=='emergency' for r in rows[color]),
            opponentEmergencyDecisions=(sum(r['source']=='emergency' for r in rows[sides[1]]) if kinds[sides[1]]=='bounded-misty' else None),
            candidateBookMoves=sum(r['source']=='book' for r in rows[color])))
    keys = [(r['opponent'],r['seed'],r['color']) for r in records]
    assert 0 < len(keys) == len(set(keys)) <= 8
    assert set(keys) == {(r['opponent'],r['seed'],r['color']) for r in index['selectedGames']}
    report = dict(passed=True, scope='Closed-window commands, raw private inputs, both clocks, telemetry and guard/book contracts',
        createdAt=datetime.now(timezone.utc).isoformat(), snapshot=str(snapshot.relative_to(ROOT)),
        snapshotManifestSha256=sha(snapshot/'manifest.json'), auditorSha256=sha(Path(__file__)),
        wireAuditorSha256=sha(ROOT/'benchmarks/misty_v1_opponents/match.py'),
        decisionContractSha256=sha(ROOT/'benchmarks/misty_v1_opponents/decision_contract.py'),
        stage=stage, gamesAudited=len(records), games=records, strengthConclusion=False, candidateChanged=False,
        limitations=['Only successful closed records are in this window; final all-attempt ledger audit remains required.',
                    'Smoke games are deliberately truncated and are not strength results.'])
    args.report.parent.mkdir(parents=True, exist_ok=True)
    with args.report.open('x') as handle:
        json.dump(report,handle,indent=2)
        handle.write('\n')
    print(json.dumps(dict(passed=True, stage=stage, gamesAudited=len(records),
        candidateDecisions=sum(r['candidateDecisions'] for r in records),
        candidateEmergencyDecisions=sum(r['candidateEmergencyDecisions'] for r in records)),indent=2))


if __name__ == '__main__':
    main()
