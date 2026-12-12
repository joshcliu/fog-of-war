"""Exercise the exact CLI commands; initial position is public to both players."""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
from referee import Bot, FowBoard, fow_moves, observation
from benchmarks.misty_search_factorial.commands import ARMS, command
from benchmarks.misty_soft_selection.guard_contract import audit_row


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--parent', type=Path, required=True)
    p.add_argument('--refinement', type=Path, required=True)
    p.add_argument('--arm', choices=ARMS, required=True)
    p.add_argument('--seed', type=int, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--disabled-wrapper', action='store_true')
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=False)
    metrics = a.output / 'metrics.jsonl'
    cmd = command(json.loads(a.parent.read_text()), json.loads(a.refinement.read_text()),
                  a.arm, a.seed, metrics, disabled_wrapper=a.disabled_wrapper)
    report = dict(command=cmd, arm=a.arm, passed=False, strengthEvidence=False)
    bot = None
    try:
        started = time.monotonic()
        bot = Bot(cmd, True, 180., 2.)
        report['startupSeconds'] = time.monotonic() - started
        board = FowBoard()
        view = observation(board, True)
        bot.observe(view, 0)
        move, charged = bot.move(180.)
        report.update(move=move, chargedSeconds=charged, inputObservation=view,
                      protocol=bot.protocol_snapshot())
        assert move in {m.uci() for m in fow_moves(board)}
        bot.close()
        bot = None
        rows = [json.loads(line) for line in metrics.read_text().splitlines()]
        assert len(rows) == 1
        row = rows[0]
        assert row['move'] == move and row['source'] != 'emergency'
        assert row['inputClockSeconds'] == 180 and row['budgetSeconds'] == 5
        assert row['decisionSeconds'] <= row['budgetSeconds'] + .1
        assert row['decisionSeconds'] <= charged + .002
        assert row['treeNodes'] <= 8192 and row['virtualBytes'] < 6 * 1024**3
        assert bool(row.get('softNeighborhood')) == ('S' in a.arm)
        audit_row(row)
        report.update(passed=True, metrics=row)
    except BaseException as error:
        report['error'] = repr(error)
        raise
    finally:
        if bot is not None:
            bot.close()
        (a.output / 'report.json').write_text(json.dumps(report, indent=2) + '\n')


if __name__ == '__main__':
    main()
