"""Teacher-forced private histories, original clocks, and the production controller."""
import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.misty_tree_refinement.configuration import configure
from benchmarks.misty_soft_selection.adapter import controller_type
from benchmarks.misty_supervised.validate import validate
from benchmarks.misty_soft_selection.guard_contract import audit_row


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--manifest', type=Path, required=True)
    p.add_argument('--case', type=Path, required=True)
    p.add_argument('--seed', type=int, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--soft-neighborhood', action='store_true')
    a = p.parse_args()
    case = json.loads(a.case.read_text())
    count = validate(case)
    a.output.mkdir(parents=True, exist_ok=False)
    m = json.loads(a.manifest.read_text())
    configure(m['stockfish'], m['source'], enabled=True, resolve_throughout=True)
    import chess
    c = controller_type(a.soft_neighborhood)(case['side'] == 'white', a.seed)
    pending, rows = [], []
    try:
        with (a.output / 'decisions.jsonl').open('x') as stream:
            for event in case['events']:
                if event['kind'] == 'own':
                    c.own = chess.Move.from_uci(event['ownMove'])
                pending.append(event['observation'])
                if 'clock' not in event:
                    continue
                move, row = c.play(pending, event['clock'], case['increment'])
                pending.clear()
                rows.append(row)
                stream.write(json.dumps(row) + '\n')
                stream.flush()
                assert move in c.history.legal_moves()
                assert row['decisionSeconds'] <= row['budgetSeconds'] + .1
                assert row['virtualBytes'] < 6 * 1024**3 and row['treeNodes'] <= 8192
                assert bool(row.get('softNeighborhood')) == a.soft_neighborhood
                audit_row(row)
        assert len(rows) == count
        summary = dict(decisions=count, softNeighborhood=a.soft_neighborhood,
            emergencies=sum(r['source'] == 'emergency' for r in rows),
            cancelledOptionalGuards=sum(sum(not g['completed'] for g in r['guards']) for r in rows),
            maxOverrun=max(r['decisionSeconds']-r['budgetSeconds'] for r in rows),
            strengthEvidence=False)
        (a.output / 'summary.json').write_text(json.dumps(summary, indent=2) + '\n')
    finally:
        c.close()


if __name__ == '__main__':
    main()
