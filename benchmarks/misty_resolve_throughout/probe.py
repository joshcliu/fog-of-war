"""Private-history phase diagnostic. No referee boards or strength claims."""
import argparse
import json
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_supervised.validate import validate
from benchmarks.misty_resolve_throughout.configuration import configure


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--case', type=Path, required=True)
    p.add_argument('--seed', type=int, required=True)
    p.add_argument('--stockfish', required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--resolve-throughout', action='store_true')
    a = p.parse_args()
    case = json.loads(a.case.read_text())
    count = validate(case)
    a.output.mkdir(parents=True, exist_ok=False)
    configuration = configure(a.stockfish, a.resolve_throughout)
    import chess
    import fow_chess.engine_v2 as engine_module
    from benchmarks.misty_deadline_contract.adapter import Controller
    controller = Controller(case['side'] == 'white', a.seed)
    engine = controller.strategy._engine
    original_solve = engine_module.solve_multiroot_rust_tree
    calls = []

    def traced_solve(*args, **kwargs):
        observed = getattr(engine, '_observed_plies', 0)
        actual = bool(kwargs['resolve_gadget'])
        expected = engine.resolve_gadget and (a.resolve_throughout or observed + 1 <= 14)
        assert actual == expected, 'Actual solver phase differs from profile'
        calls.append({'observedPlies': observed, 'resolveGadget': actual})
        return original_solve(*args, **kwargs)

    engine_module.solve_multiroot_rust_tree = traced_solve
    rows = []
    pending = []
    try:
        with (a.output / 'decisions.jsonl').open('x') as stream:
            for event in case['events']:
                if event['kind'] == 'own':
                    controller.own = chess.Move.from_uci(event['ownMove'])
                pending.append(event['observation'])
                if 'clock' not in event:
                    continue
                before = len(calls)
                move, row = controller.play(pending, event['clock'], case['increment'])
                pending.clear()
                row['solverCalls'] = calls[before:]
                row['profile'] = configuration
                rows.append(row)
                stream.write(json.dumps(row) + '\n')
                stream.flush()
                assert move in controller.history.legal_moves()
                assert row['virtualBytes'] < 6 * 1024**3
                assert row['decisionSeconds'] <= row['budgetSeconds'] + .1
        assert len(rows) == count
        late = [c for c in calls if c['observedPlies'] + 1 > 14]
        assert late, 'No post-opening solver call; invalid diagnostic coverage'
        assert all(c['resolveGadget'] == a.resolve_throughout for c in late)
        summary = dict(decisions=count, emergencies=sum(r['source'] == 'emergency' for r in rows),
                       postOpeningCalls=len(late), postOpeningResolvingCalls=sum(c['resolveGadget'] for c in late),
                       maxOverrun=max(r['decisionSeconds'] - r['budgetSeconds'] for r in rows),
                       configuration=configuration, strengthEvidence=False)
        (a.output / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    finally:
        engine_module.solve_multiroot_rust_tree = original_solve
        controller.close()


if __name__ == '__main__':
    main()
