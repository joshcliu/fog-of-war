"""Reuse the frozen wire/clock referee and additionally audit both idle policies."""
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.misty_v1_opponents import match
from benchmarks.misty_idle_budget.match import audit_idle


def main():
    # Both bots use the existing bounded-misty command and protocol contract.
    match.main()
    out=Path(sys.argv[sys.argv.index('--output')+1])
    audit=json.loads((out/'audit.json').read_text())
    counts=[]
    for path in sorted(out.glob('*metrics.jsonl')):
        rows=[json.loads(s) for s in path.read_text().splitlines()]
        activated=recovered=0
        for row in rows:
            a,r=audit_idle(row);activated+=a;recovered+=r
        counts.append(dict(file=path.name,decisions=len(rows),activations=activated,recoveries=recovered))
    assert len(counts)==2
    audit['idleContracts']=counts
    (out/'audit.json').write_text(json.dumps(audit,indent=2)+'\n')


if __name__=='__main__':main()
