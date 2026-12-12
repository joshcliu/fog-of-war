"""Safety prerequisite for preparing a leaf outside the ordinary engine process."""
import json
import subprocess
from pathlib import Path
from hashlib import sha256

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).parent
CORPUS = ROOT / 'results/local-v6-sibling-scores-2026-11-21-v1/qualification/roster.json'
SPECIAL = ["k3r3/8/8/8/8/8/8/4K2R w K - 0 1","4k2r/8/8/8/8/8/8/K3R3 b k - 0 1",
           "k7/6P1/8/8/8/8/8/4K3 w - - 0 1","k7/8/8/3pP3/8/8/8/4K3 w - d6 0 1"]

def run(out, src, engine):
    probe = out / "eval-order"
    subprocess.run(["c++","-std=c++17","-O3","-pthread","-I",src,HERE/"score_order.cpp","-o",probe],check=True)
    boards=list(dict.fromkeys([*SPECIAL,*(fen for row in json.loads(CORPUS.read_bytes()) for fen in row["boards"])]))
    def evaluate(sequence):
        rows=subprocess.check_output([probe,engine],input="\n".join(sequence)+"\n",text=True,timeout=180).splitlines()
        return {fen:dict(x.split("=") for x in row.split()) for fen,row in zip(sequence,rows,strict=True)}
    forward=evaluate(boards)
    reverse=evaluate(list(reversed(boards)))
    changes=[]
    for fen in boards:
        a,b=forward[fen],reverse[fen]
        assert a.keys()==b.keys() and a
        different={m:[float(a[m]),float(b[m])] for m in a if a[m]!=b[m]}
        if different: changes.append(dict(fen=fen,changes=different))
    result=dict(boards=len(boards),comparisons=sum(map(len,forward.values())),differentBoards=len(changes),
                differentScores=sum(len(x['changes']) for x in changes),examples=changes,
                engineSha256=sha256(Path(engine).read_bytes()).hexdigest(),scoresMayBeReused=not changes)
    (out/"score-order.json").write_text(json.dumps(result,indent=2)+"\n")
    return result

if __name__ == "__main__":
    import sys
    from benchmarks.compute_slot import compute_slot
    out,src,engine=map(Path,sys.argv[1:])
    with compute_slot(out.name):
        out.mkdir(exist_ok=False)
        print({k:v for k,v in run(out,src,engine).items() if k!='examples'})
