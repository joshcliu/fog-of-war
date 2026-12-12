"""Existing referee/clock/idle audits plus the exact controlled-growth arm."""
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.misty_seed_once.match import main as parent_main


def main():
    parent_main()
    out=Path(sys.argv[sys.argv.index('--output')+1])
    paths=list(out.glob('*-metrics.jsonl'))
    candidate=next(p for p in paths if not p.name.endswith('-opponent-metrics.jsonl'))
    opponent=next(p for p in paths if p.name.endswith('-opponent-metrics.jsonl'))
    rows=[json.loads(s) for s in candidate.read_text().splitlines()]
    others=[json.loads(s) for s in opponent.read_text().splitlines()]
    assert rows and others
    for row in rows:
        config=row['controlledGrowth']
        assert config==dict(enabled=True,expansionBudget=100,softSelection=True,
            refineAtNodeCeiling=True,defaultChanged=False)
        assert len(row['roots'])<=32 and row['treeNodes']<=8192
    assert all('controlledGrowth' not in row for row in others)
    path=out/'audit.json';audit=json.loads(path.read_text())
    audit['controlledGrowth']=dict(candidateDecisions=len(rows),parentDecisions=len(others),
        exactConfiguration=True,sourceUnchanged=True)
    path.write_text(json.dumps(audit,indent=2)+'\n')


if __name__=='__main__':main()
