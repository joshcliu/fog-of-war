"""One real protocol turn per adapter mode; not a scored game."""
import argparse
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
from referee import Bot, FowBoard, fow_moves, observation


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--manifest', type=Path, required=True)
    p.add_argument('--mode', choices=('parent', 'off', 'on'), required=True)
    p.add_argument('--seed', type=int, required=True)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    a.output.mkdir(parents=True, exist_ok=False)
    m = json.loads(a.manifest.read_text())
    entry = 'misty_tree_refinement' if a.mode == 'parent' else 'misty_soft_selection'
    metrics = a.output / 'metrics.jsonl'
    command = [m['python'], str(ROOT / 'benchmarks' / entry / 'adapter.py'),
        '--bounded', '--king-guard', '--deadline-contract', '--coalesced-kluss',
        '--resolve-throughout', '--tree-refinement', '--source', m['source'],
        '--seed', str(a.seed), '--stockfish', m['stockfish'], '--metrics', str(metrics)]
    if a.mode == 'on':
        command.append('--soft-neighborhood')
    report = dict(command=command, mode=a.mode, passed=False, strengthEvidence=False)
    bot = None
    try:
        started = time.monotonic()
        bot = Bot(command, True, 180., 2.)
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
        assert row['kingGuard']['completed'] and not row['guardIncomplete']
        assert bool(row.get('softNeighborhood')) == (a.mode == 'on')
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
