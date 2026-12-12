"""Load only the archived planner sources and replay the packaged move-commit path."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZipFile

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot

PROBE="""
import json, sys
from pathlib import Path
from types import SimpleNamespace
from time import monotonic
root,fixture,reference,library=(Path(arg).resolve() for arg in sys.argv[1:5])
sys.path[:0]=[str(root),*sys.argv[5:]]
from residual_core import Reuse
from residual_player import Player
model=Reuse(library,root/'opponent-replies.npz')
assert 'torch' not in sys.modules
expected=json.loads(reference.read_text())['rows']
cases=json.loads(fixture.read_text())
matched=0; touches=0; peak=0.
for c,old in zip(cases,expected,strict=True):
    row=dict(c['row'])
    roots=[row['roots'][j] for j in c['order']]
    choices=model.choose(row,c['views'],c['actions'],roots,monotonic()+30)
    for actual,original in zip(choices['stages'],old['portable']['stages'],strict=True):
        assert actual['n']==original['n'] and actual['choice']==original['choice']
        peak=max(peak,*(abs(x-y) for x,y in zip(actual['values'],original['values'],strict=True)))
        matched+=1
    row.update(roots=roots[:32],currentWorlds=128)
    class Ledger:
        snapshot=SimpleNamespace(endpoint=row['endpoint'],digest=row['digest'],generation=1)
        def sample_root_fens(self,*,n,rng):
            return rng.sample(roots,n)
        def validate(self,s):
            assert s==self.snapshot
    player=object.__new__(Player)
    player.model=model;player.views=c['views'];player.window=-1
    # A tiny deadline retains v5's original move before sampling.
    assert player.play(Ledger(),row,set(c['actions']),monotonic()+.02)['move']==row['move']
    result=player.play(Ledger(),row,set(row['kingGuard']['counts']),monotonic()+30)
    assert result['source']=='checked 128' and result['move'] in result['actions']
    assert player.play(Ledger(),row,set(c['actions']),monotonic()+30)['source']=='native'
    touches+=1
assert matched==2*len(cases) and peak<1e-5 and 'torch' not in sys.modules
assert all(not getattr(m,'__file__',None) or Path(m.__file__).resolve().is_relative_to(root)
           for n,m in sys.modules.items() if n.startswith('benchmarks.'))
print(json.dumps(dict(checkedStages=matched,integratedDecisions=touches,maxValueDifference=peak,torchImported=False)))
"""


def check():
    import chess,numpy
    folder=ROOT/"results/local-residual-search-player-2026-11-17-v2"
    archive=folder/"fogitos-32-plus-96-private-search-rc1.zip"
    fixture=ROOT/"results/local-wide-policy-qualification-2026-11-17-v1/fixtures.json"
    reference=ROOT/"results/local-portable-private-replies-2026-11-17-v1/review.json"
    library=ROOT/"results/local-wide-private-policy-reuse-2026-11-17-v1/wide-policy.so"
    with tempfile.TemporaryDirectory() as temp, ZipFile(archive) as z:
        root=Path(temp)
        manifest=json.loads(z.read("package-manifest.json"))["files"]
        for n in manifest:
            # The research solver is portable. Use platform-local NumPy/chess and the Mac library in this probe.
            if n.startswith(("benchmarks/private_danger/","benchmarks/king_posterior/","benchmarks/conditional_king/")) or "/" not in n:
                if n.endswith((".py",".json",".npz")):
                    content=z.read(n);assert sha256(content).hexdigest()==manifest[n]["sha256"]
                    path=root/n;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(content)
        arguments=[sys.executable,"-I","-S","-B","-c",PROBE,str(root),str(fixture),str(reference),str(library)]
        sites={str(Path(m.__file__).resolve().parents[1]) for m in (chess,numpy)}
        r=subprocess.run([*arguments,*sorted(sites)],cwd=root,check=True,text=True,stdout=subprocess.PIPE)
    receipt=json.loads(r.stdout)
    receipt.update(archive=sha256(archive.read_bytes()).hexdigest(),platform=sys.platform,
                   library=sha256(library.read_bytes()).hexdigest(),linuxWireChecked=False)
    with (folder/"archive-replay-check.json").open("x") as f:json.dump(receipt,f,indent=2)
    print(receipt)


if __name__=="__main__":
    with compute_slot("check packaged private search and legal delivery"):
        check()
