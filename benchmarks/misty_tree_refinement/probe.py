"""Paired authentic private histories with unmodified recorded clocks."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_supervised.validate import validate
from benchmarks.misty_tree_refinement.configuration import configure
from benchmarks.misty_tree_refinement.trace import Trace


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--stockfish', required=True)
    parser.add_argument('--source', required=True)
    parser.add_argument('--case', type=Path, required=True)
    parser.add_argument('--seed', type=int, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--tree-refinement', action='store_true')
    parser.add_argument('--resolve-throughout', action='store_true')
    args = parser.parse_args()
    case = json.loads(args.case.read_text())
    count = validate(case)
    args.output.mkdir(parents=True, exist_ok=False)
    configuration = configure(args.stockfish, args.source, enabled=args.tree_refinement,
                              resolve_throughout=args.resolve_throughout)
    import chess
    import fow_bounded as runtime
    from benchmarks.misty_deadline_contract.adapter import Controller
    controller = Controller(case['side'] == 'white', args.seed)
    pending, rows = [], []
    try:
        with (args.output / 'decisions.jsonl').open('x') as stream:
            for event in case['events']:
                if event['kind'] == 'own':
                    controller.own = chess.Move.from_uci(event['ownMove'])
                pending.append(event['observation'])
                if 'clock' not in event:
                    continue
                trace = Trace(runtime)
                trace.install()
                try:
                    move, row = controller.play(pending, event['clock'], case['increment'])
                    row['treeRefinement'] = trace.report()
                finally:
                    trace.close()
                pending.clear()
                rows.append(row)
                stream.write(json.dumps(row) + '\n')
                stream.flush()
                assert move in controller.history.legal_moves()
                assert row['virtualBytes'] < 6 * 1024**3
                assert row['decisionSeconds'] <= row['budgetSeconds'] + .1
                assert row['treeNodes'] <= runtime.MAX_TREE_NODES
        assert len(rows) == count
        summary = dict(decisions=count, emergencies=sum(r['source'] == 'emergency' for r in rows),
            capacityStops=sum(bool(r['treeRefinement']['capacityExceptions']) for r in rows),
            frozenDecisions=sum(r['treeRefinement']['frozen'] for r in rows),
            refinedDecisions=sum(r['treeRefinement']['frozen'] and
                r['iterations'] > r['treeRefinement']['frozenAfterCheckpoint'] + 32 for r in rows),
            maxOverrun=max(r['decisionSeconds'] - r['budgetSeconds'] for r in rows),
            configuration=configuration, strengthEvidence=False)
        (args.output / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    finally:
        controller.close()


if __name__ == '__main__':
    main()
