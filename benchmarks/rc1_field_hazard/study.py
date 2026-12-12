"""Seal a risk forecast for every actual v5 decision in 50 eligible field games."""
import json
from pathlib import Path
import subprocess
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.paper_clock import study as shared
from benchmarks.submission_composition.study import read,save,sha


def main(path):
    p=read(path);out=ROOT/p['output']
    for f,h in p['hashes'].items():assert sha(ROOT/f)==h,f
    out.mkdir(exist_ok=False);save(out/'protocol.json',p)
    cases=read(ROOT/p['packets'])
    assert len({c['id'] for c in cases})==len(cases)==50
    cpp=Path(__file__).with_name('probe.cpp')
    subprocess.run(['c++','-std=c++17','-O3','-I',ROOT/'native',cpp,'-o',out/'probe'],check=True)
    save(out/'build.json',{'binary':sha(out/'probe'),'native':sha(ROOT/'native/belief.cpp'),'cpp':sha(cpp)})
    alloc=shared.hardware(p['resources'],32);shared.bounded.LANES=alloc['lanes'];save(out/'allocation.json',alloc)
    def one(case,lane):
        d=out/'games'/case['id']
        lines=[];moves=[]
        for t in case['turns']:
            if t['move'] is None:continue
            moves.append(t['move']);lines.extend(t['views']);lines.append('move '+t['move'])
        r=shared.bounded.run_logged([out/'probe',case['side'],case['seeds'][0]],d,lane,input_text='\n'.join(lines)+'\n',timeout=900)
        if r['returncode']: raise RuntimeError((d/'stderr.txt').read_text()[-900:])
        f=d/'stdout.txt'
        assert [line.split()[0] for line in f.read_text().splitlines()]==moves
        return dict(ok=True,id=case['id'],moves=len(moves),sha256=sha(f))
    def receipt(row):
        with (out/'receipts.jsonl').open('a') as f:print(json.dumps(row),file=f)
        print(row.get('id'),row.get('error',''),flush=True)
    rows=shared.schedule(cases,alloc['lanes'],one,receipt)
    save(out/'summary.json',dict(closed=len(rows),ok=sum(bool(r['ok']) for r in rows),moves=sum(r.get('moves',0) for r in rows),hash=sha(out/'receipts.jsonl')))
    assert len(rows)==50 and all(r['ok'] for r in rows)


if __name__=='__main__':main(Path(sys.argv[1]).resolve())
