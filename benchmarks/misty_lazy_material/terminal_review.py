"""Re-read the closed local screen and cancellation diagnostic under the lock."""
import hashlib
import json
from pathlib import Path
import sys
from datetime import datetime, timezone

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.misty_tree_capacity.safety import audit
from benchmarks.misty_lazy_material.local_screen import schedule, summarize


def main():
    out = ROOT/'results/misty-lazy-material-terminal-review-2026-11-04-v1'
    out.mkdir(exist_ok=False)
    pins = {}

    def raw(path):
        path = ROOT/path
        data = path.read_bytes()
        pins[str(path)] = hashlib.sha256(data).hexdigest()
        return data

    def read(path):
        return json.loads(raw(path))

    def verify_study(plan_path):
        plan = read(plan_path)
        base = ROOT/plan['output']
        assert read(base/'protocol.json') == plan
        progress = read(base/'progress.json')
        assert progress['status'] == 'completed'
        for a in progress['attempts']:
            assert a['status'] == 'completed' and a['returncode'] == 0 and a['error'] is None
            assert 0 <= a['peakRssBytes'] < 6*1024**3
        for name, digest in plan['hashes'].items():
            assert hashlib.sha256(raw(Path(name))).hexdigest() == digest, name
            if name.startswith('benchmarks/'):
                assert hashlib.sha256(raw(base/'source-snapshot'/name)).hexdigest() == digest, name
        runtime = read(plan['manifest'])
        for name, digest in runtime['nativeModuleHashes'].items():
            assert hashlib.sha256(raw(Path(name))).hexdigest() == digest, name
        return plan, base, progress, runtime

    result = dict(passed=False, newGames=0, nativeSearch=False, inputHashes=pins)
    try:
        plan_path = Path('benchmarks/plans/macos-misty-lazy-material-screen-2026-11-04-v1.json')
        plan, base, progress, runtime = verify_study(plan_path)
        specs = schedule(plan)
        assert len(progress['attempts']) == 25
        assert [a['id'] for a in progress['attempts']] == ['contracts'] + [f"screen-{s['seed']}-{s['color']}" for s in specs]
        assert read(base/'contracts/result.json')['passed']
        total = summarize(base, specs, progress['attempts'][1:])
        assert total == read(base/'screen-summary.json')
        assert total['completedGames'] == 24 and not total['partial'] and total['cleanAudits']
        assert total['technicalFailures'] == total['forfeits'] == 0
        gate = read(base/'gate.json')
        assert gate['summary'] == total and gate['passed'] == (total['points'] >= 15)
        assert not gate['linuxValidated'] and not gate['goalComplete']
        identity = read(base/'candidate-identity.json')
        assert identity['sourcePins'] == plan['hashes']
        assert identity['protocolSha256'] == hashlib.sha256(raw(plan_path)).hexdigest()
        assert identity['nativeModuleHashes'] == runtime['nativeModuleHashes']
        games = []
        for spec in specs:
            folder = base/f"screen-{spec['seed']}-{spec['color']}"
            replay = read(folder/'replay.json')
            groups = [[json.loads(s) for s in raw(folder/(role+'.jsonl')).splitlines()]
                      for role in ('candidate', 'parent')]
            sides = [spec['color'], 'black' if spec['color'] == 'white' else 'white']
            audit(replay, dict(zip(sides, groups)), dict.fromkeys(sides, 8192), spec)
            commands = []
            for i, (arm, role) in enumerate(zip(('lazy', 'parent'), ('candidate', 'parent'))):
                commands.append([runtime['pythonPath'], str(ROOT/'benchmarks/misty_lazy_material/local_wire.py'),
                    '--arm', arm, '--bounded', '--king-guard', '--deadline-contract',
                    '--seed', str(spec['seed']+1000000*i), '--stockfish', runtime['stockfish'],
                    '--metrics', str(folder/(role+'.jsonl'))])
            assert read(folder/'commands.json') == (commands if spec['color'] == 'white' else commands[::-1])
            recorded = read(folder/'audit.json')
            assert recorded['passed'] and not recorded['errors']
            assert recorded['decisions'] == [len(g) for g in groups]
            assert recorded['emergencies'] == [sum(r['source'] == 'emergency' for r in g) for g in groups]
            for i, rows in enumerate(groups):
                for row in rows:
                    assert 'timingProfile' not in row and row['virtualBytes'] == 0
                    assert row['uci']['restarts'] == row['uci']['hardKills'] == 0
                    assert len(row['roots']) <= 32 and row['currentWorlds'] <= 262144
                    assert (row.get('lazyMaterial') or {}).get('enabled', False) == (i == 0)
            last = groups[0][-1]
            king = last.get('kingGuard') or {}
            counts = king.get('counts') or {}
            summary = read(folder/'summary.json')
            assert summary['result'] == replay['result'] and summary['reason'] == replay['reason']
            assert summary['plies'] == len(replay['frames'])-1 and not summary['failure']
            expected_score = (.5 if replay['result'] == '1/2-1/2' else
                float(replay['result'] == ('1-0' if spec['color'] == 'white' else '0-1')))
            assert summary['score'] == expected_score
            games.append(dict(seed=spec['seed'], color=spec['color'], score=summary['score'],
                reason=replay['reason'], decisions=recorded['decisions'],
                emergencies=recorded['emergencies'], roleOrder=['candidate','parent'],
                finalSource=last['source'], finalKingScanComplete=king.get('completed'),
                finalZeroRiskActions=sum(v[1] == 0 for v in counts.values()) if counts else None))
        diag, db, dp, _ = verify_study(Path('benchmarks/plans/macos-misty-search-stop-2026-11-04-v1.json'))
        dg = read(db/'gate.json')
        assert dg['passed'] and len(dp['attempts']) == dg['processes'] == 13
        assert read(db/'contracts/result.json')['passed']
        results = [read(db/a['id']/'result.json') for a in dp['attempts'][1:]]
        assert dg['results'] == results
        for i in (0, 2):
            assert results[i]['before'] == results[i+1]['before']
            assert results[i]['fingerprint'] == results[i+1]['fingerprint']
        reasons = [c['reason'] for r in results if r['case'] is not None
                   for c in r['cancellations'] if c['phase'] == 'search']
        assert dg['searchCancellationReasons'] == reasons
        result.update(passed=True, checkedAt=datetime.now(timezone.utc).isoformat(),
            screen=dict(points=total['points'], wins=total['wins'], draws=total['draws'], losses=total['losses'],
                games=games, advanced=gate['passed'], sourcePins=len(plan['hashes']),
                candidateDecisions=sum(g['decisions'][0] for g in games),
                candidateEmergencyDecisions=sum(g['emergencies'][0] for g in games)),
            diagnostic=dict(processes=13, sourcePins=len(diag['hashes']), reasons=reasons,
                strengthEvidence=False, exactHistoricalTimedReproduction=False),
            evidenceHost='macOS', linuxValidated=False, goalComplete=False)
    except BaseException as exc:
        result['error'] = repr(exc)
        raise
    finally:
        (out/'review.json').write_text(json.dumps(result, indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('inputHashes','screen')}, indent=2))
    print(json.dumps({k:v for k,v in result['screen'].items() if k != 'games'}, indent=2))


if __name__ == '__main__':
    main()
