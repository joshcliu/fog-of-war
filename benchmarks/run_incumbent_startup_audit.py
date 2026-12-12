"""Bounded startup-only diagnostics for the unchanged frozen Linux incumbent."""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / 'benchmarks'), str(ROOT / 'vendor/mit-starter')]
from compute_slot import compute_slot
from referee import Bot, BotFailure, INITIALIZATION_SECONDS
from run_depth_eval import verify_files
from sketch5_parallel import hardware_gate, save, sha
from run_host_latency_snapshot import snapshot


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--plan', type=Path, required=True)
    args = parser.parse_args()
    plan = json.loads(args.plan.read_text())
    assert plan['status'] == 'registered'
    out = ROOT / plan['output']
    out.mkdir(parents=True, exist_ok=False)
    rows = []
    with compute_slot(plan['id']):
        verify_files(plan)
        save(out / 'protocol.json', plan)
        save(out / 'hardware.json', hardware_gate())
        save(out / 'provenance.json', dict(protocolSha256=sha(args.plan)))
        save(out / 'host-before.json', snapshot())
        end = time.monotonic() + plan['wallSeconds']
        for i in range(plan['trials']):
            verify_files(plan)
            assert time.monotonic() < end, 'Registered wall budget exhausted'
            seed = plan['seed'] + i
            color = 'white' if i % 2 == 0 else 'black'
            command = [str(ROOT / plan['binary']), '--mode', 'research',
                '--seconds', '1', '--worlds', '256', '--capacity', '1000000',
                '--retained-worlds', '4096', '--recovery-checkpoints', '0',
                '--seed', str(seed), '--metrics', str(out / f'{seed}-metrics.jsonl')]
            start = time.monotonic()
            row = dict(seed=seed, color=color, command=command, ready=False)
            bot = None
            try:
                bot = Bot(command, color == 'white', 30., .5)
                row.update(ready=True, seconds=time.monotonic() - start,
                           protocol=bot.protocol_snapshot())
            except BotFailure as error:
                row.update(seconds=time.monotonic() - start, error=str(error),
                    stderr=getattr(error, 'private_diagnostics', ''),
                    protocol=getattr(error, 'protocol', None))
            finally:
                if bot is not None:
                    bot.close()
            rows.append(row)
            save(out / 'progress.json', dict(status='startup-only diagnostics',
                checkedAt=datetime.now(timezone.utc).isoformat(), trials=rows,
                strengthEvidence=False, gamesAuthorized=False))
            print(json.dumps({k:row[k] for k in ('seed', 'color', 'ready', 'seconds')}), flush=True)
        verify_files(plan)
        save(out / 'host-after.json', snapshot())
        save(out / 'summary.json', dict(trials=len(rows), ready=sum(r['ready'] for r in rows),
            failed=sum(not r['ready'] for r in rows), maxSeconds=max(r['seconds'] for r in rows),
            refereeInitializationSeconds=INITIALIZATION_SECONDS, strengthEvidence=False,
            gamesAuthorized=False, interpretation='All observations count. Failure-free restarts do not erase the original failure or prove its cause resolved. No binary, clock or host setting changed.'))
        save(out / 'progress.json', dict(status='complete; review required before any games',
            trials=rows, strengthEvidence=False, gamesAuthorized=False))


if __name__ == '__main__':
    main()
