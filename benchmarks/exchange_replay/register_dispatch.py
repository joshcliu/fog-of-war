"""Generate the runnable hardware manifest from the sealed exchange-branch registration."""
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha

def register():
    first=ROOT/'benchmarks/plans/sketch5-exchange-branches-2026-11-17-v1.json'
    p=read(first)
    base=read(ROOT/p['base'])
    p.update(resourceDescription=p['resources'],resources=base['resources'],predecessor=str(first.relative_to(ROOT)),
             admissionCorrection='Hardware admission expected a resources object but a description occupied that key. Prior run stopped before any worker or outcome. Only resource-field structure and dispatch/output identifiers changed.')
    assert isinstance(p['resources']['maximumWorkers'],int)
    p['id']+='-dispatch2'
    p['output']='results/'+p['id']
    p['hashes'][str(first.relative_to(ROOT))]=sha(first)
    dest=first.with_name(p['id']+'.json')
    if dest.exists(): assert read(dest)==p
    else: save(dest,p)

if __name__=='__main__':
    with compute_slot('register or verify runnable exchange-branch manifest'):
        register()
