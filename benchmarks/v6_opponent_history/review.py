"""Audit positive sibling witnesses with the submitted v6 move generator."""
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock.study import save,sha
from benchmarks.v6_opponent_history.siblings import path_record,referee


def verify():
    source=Path(__file__).with_name("native_review.cpp")
    native=ROOT/"results/sketch5-v5-hard-deadline-reserve-2026-11-19-v1/sources"
    evidence=ROOT/"results/local-v6-opponent-history-siblings-2026-11-21.json"
    rows=json.loads(evidence.read_bytes())["cases"]
    paths=[]; pairs=[]
    for r in rows:
        for kind,p in r["examples"].items():
            pairs.append((kind,r["side"]=="white"))
            paths.extend([p["path"],p["other"]])
    with TemporaryDirectory() as tmp:
        exe=Path(tmp)/"verify"
        subprocess.run(["c++","-std=c++17","-O2","-I",str(native),str(source),"-o",str(exe)],check=True)
        text=subprocess.check_output([str(exe)],input="".join(" ".join(p)+"\n" for p in paths),text=True)
    records=[]
    for line,path in zip(text.splitlines(),paths,strict=True):
        fen,black,white,menu=line.split("\t")
        board,_,obs=path_record(path)
        assert [black,white]==[" ".join(obs[c]) for c in (False,True)]
        assert menu.split()==sorted(m.uci() for m in referee.fow_moves(board))
        records.append((fen,[black,white],menu))
    for i,(kind,side) in enumerate(pairs):
        left,right=records[2*i:2*i+2]
        assert left[0]!=right[0] and left[2]==right[2]
        assert left[1][side]!=right[1][side]
        l,r=left[1][not side],right[1][not side]
        assert l.split()[-1]==r.split()[-1] and (l==r)==(kind=="wholeHistory")
    out=evidence.with_name(evidence.stem+"-review.json")
    if out.exists():raise FileExistsError(out)
    save(out,dict(witnessPairs=len(pairs),paths=len(paths),evidence=sha(evidence),native=sha(native/"belief.cpp"),
                  reviewer=sha(Path(__file__)),probe=sha(source)))
    print("Verified",len(pairs),"witness pairs independently with both rules implementations")


if __name__=="__main__":
    with compute_slot("v6 opposing-history witness cross-check"):verify()
