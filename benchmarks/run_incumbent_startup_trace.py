"""Trace frozen-incumbent startup only; no games, repairs or automatic retries."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shlex
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'benchmarks'), str(ROOT / 'vendor/mit-starter')]
from compute_slot import compute_slot
from referee import Bot, BotFailure, INITIALIZATION_SECONDS
from run_depth_eval import verify_files
from run_host_latency_snapshot import snapshot
from sketch5_parallel import hardware_gate, save, sha


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    assert plan['status'] == 'registered' and INITIALIZATION_SECONDS == 15
    out = ROOT / plan['output']
    out.mkdir(parents=True, exist_ok=False)
    progress = dict(status='waiting', trials=[], strengthEvidence=False,
                    gamesAuthorized=False, promotion=False)

    def checkpoint(**updates):
        progress.update(updates, checkedAt=datetime.now(timezone.utc).isoformat())
        save(out / 'progress.json', progress)

    checkpoint()
    try:
        with compute_slot(plan['id']):
            verify_files(plan)
            save(out / 'protocol.json', plan)
            save(out / 'hardware.json', hardware_gate())
            save(out / 'provenance.json', dict(protocolSha256=sha(args.plan),
                 binarySha256=sha(ROOT / plan['binary']),
                 stockfishSha256=sha(ROOT / plan['stockfish'])))
            save(out / 'host-before.json', snapshot())
            end = time.monotonic() + plan['wallSeconds']

            def probe(label, seed, side, instrumented, engine=None):
                assert time.monotonic() < end, 'Registered diagnostic budget exhausted'
                verify_files(plan)
                folder = out / label
                folder.mkdir(exist_ok=False)
                engine = engine or ROOT / plan['stockfish']
                command = [str(ROOT / plan['binary']), '--mode', 'research',
                    '--seconds', '1', '--worlds', '256', '--capacity', '1000000',
                    '--retained-worlds', '4096', '--recovery-checkpoints', '0',
                    '--seed', str(seed), '--metrics', str(folder / 'metrics.jsonl')]
                if instrumented:
                    launcher = folder / 'engine-relay'
                    relay = [sys.executable, str(ROOT / 'benchmarks/incumbent_startup_trace/relay.py'),
                             '--engine', str(engine), '--trace-dir', str(folder / 'uci')]
                    launcher.write_text('#!/bin/sh\nexec ' + shlex.join(relay) + '\n')
                    launcher.chmod(0o700)
                    command += ['--engine', str(launcher)]
                    save(folder / 'launcher.json', dict(argv=relay, sha256=sha(launcher)))
                save(folder / 'command.json', command)
                before = time.monotonic()
                row = dict(label=label, seed=seed, side=side, instrumented=instrumented,
                           ready=False, attempts=1, command=command)
                checkpoint(activeProbe=dict(label=label, seed=seed, side=side,
                                            instrumented=instrumented))
                bot = None
                try:
                    bot = Bot(command, side == 'white', 30., .5)
                    row.update(ready=True, seconds=time.monotonic() - before,
                               protocol=bot.protocol_snapshot())
                except BotFailure as error:
                    row.update(seconds=time.monotonic() - before, error=str(error),
                               stderr=getattr(error, 'private_diagnostics', ''),
                               protocol=getattr(error, 'protocol', None))
                finally:
                    if bot is not None:
                        bot.close()
                traces = []
                for path in sorted((folder / 'uci').glob('*.jsonl')):
                    events = [json.loads(line) for line in path.read_text().splitlines()]
                    sends = [e for e in events if e['event'] == 'send']
                    receives = [e for e in events if e['event'] == 'receive']
                    traces.append(dict(path=str(path.relative_to(out)), sha256=sha(path),
                        sends=[e['line'] for e in sends], receives=[e['line'] for e in receives],
                        events=len(events), samples=sum(e['event'] == 'sample' for e in events),
                        lastSend=sends[-1] if sends else None,
                        lastReceive=receives[-1] if receives else None))
                row['traces'] = traces
                save(folder / 'result.json', row)
                if instrumented:
                    assert traces and all(t['samples'] > 0 for t in traces), 'Missing instrumentation'
                    assert all(t['sends'] and t['sends'][0] == 'uci' for t in traces)
                    if row['ready']:
                        assert len(traces) == 2, 'Frozen incumbent must initialize two evaluators'
                        for trace in traces:
                            assert trace['sends'] == ['uci', 'setoption name Threads value 1',
                                'setoption name Hash value 16', 'ucinewgame', 'isready']
                            assert 'uciok' in trace['receives'] and 'readyok' in trace['receives']
                assert not (folder / 'metrics.jsonl').exists() or (folder / 'metrics.jsonl').stat().st_size == 0
                checkpoint(activeProbe=None)
                print(json.dumps({k:row[k] for k in ('label', 'instrumented', 'ready', 'seconds')}), flush=True)
                return row

            checkpoint(status='instrumentation checks')
            fixtures = []
            for i, mode in enumerate(('success', 'stall')):
                fake = out / ('fake-' + mode)
                code = "import sys,time\nfor line in sys.stdin:\n c=line.strip()\n"
                if mode == 'success':
                    code += " if c=='uci':print('id name Stockfish 14\\nuciok',flush=True)\n elif c=='isready':print('readyok',flush=True)\n"
                else:
                    code += " if c=='uci':time.sleep(12)\n"
                fake.write_text('#!' + sys.executable + '\n' + code)
                fake.chmod(0o700)
                row = probe('fixture-' + mode, plan['fixtureSeedStart'] + i, 'white', True, fake)
                if mode == 'success':
                    assert row['ready'] and len(row['traces']) == 2
                else:
                    assert not row['ready'] and 'Stockfish deadline' in row['stderr']
                    assert len(row['traces']) == 1 and row['traces'][0]['sends'] == ['uci']
                    assert 'uciok' not in row['traces'][0]['receives']
                    assert row['seconds'] >= 9.5
                fixtures.append(row)
            save(out / 'instrumentation-checks.json', dict(passed=True, fixtures=fixtures))
            checkpoint(status='startup-only pairs')
            for pair in range(plan['pairs']):
                order = (False, True) if pair % 2 == 0 else (True, False)
                side = 'white' if pair % 2 == 0 else 'black'
                for instrumented in order:
                    label = f'pair-{pair}-' + ('traced' if instrumented else 'direct')
                    row = probe(label, plan['seedStart'] + pair, side, instrumented)
                    progress['trials'].append(row)
                    checkpoint()
            verify_files(plan)
            save(out / 'host-after.json', snapshot())
            checkpoint(status='complete; diagnostic only; no automatic games',
                       failures=sum(not r['ready'] for r in progress['trials']))
    except BaseException as error:
        checkpoint(status='stopped; review required', error=repr(error))
        raise


if __name__ == '__main__':
    main()
