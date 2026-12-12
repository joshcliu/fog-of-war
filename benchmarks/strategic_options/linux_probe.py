"""Diagnose the closed Linux preflight, separating solver agreement and elapsed time."""
import json
from pathlib import Path
import sys
from time import monotonic

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.strategic_options.policy import Options,Player
from benchmarks.submission_composition.study import read,sha


def main(path):
    plan=read(path)
    out=ROOT/plan['output'];out.mkdir(exist_ok=False)
    base=ROOT/plan['source'];p=read(base/'protocol.json')
    pkg=base/'option/package'
    assert read(base/'failure.json') and not (base/'attempts.jsonl').exists()
    assert sha(pkg/'options.so')==p['expectedLibrary'] and sha(pkg/'package-manifest.json')==p['expectedPackageManifest']
    for n,h in plan['hashes'].items():assert sha(ROOT/n)==h
    fx=read(ROOT/p['fixture'])
    rows=[]
    for seconds in (.25,5.):
        engine=Options(pkg/'options.so',pkg/'options-odds.json',pkg/'options-head.json')
        start=monotonic()
        report=Player(engine).choose(fx['row'],None,[fx['view']],start+seconds)
        rows.append(dict(budget=seconds,elapsed=monotonic()-start,report=report,expected=fx['chosen']))
    (out/'review.json').write_text(json.dumps(rows,indent=2)+'\n')
    print([(r['budget'],r['elapsed'],r['report']['reason'],r['report']['move']) for r in rows],flush=True)


if __name__=='__main__':
    with compute_slot('instrument closed strategic options packaging preflight, no games'):
        main(Path(sys.argv[1]))
