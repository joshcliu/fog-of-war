"""Instrument a sealed replay only after qualification to locate where its real placement leaves the beam."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import json
import os
from statistics import median
import subprocess
import sys
import tempfile
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from referee import FowBoard
from benchmarks.compute_slot import compute_slot
from benchmarks.strategic_options.full_history_study import SOURCE
from benchmarks.strategic_options.sighting_study import digest
from benchmarks.submission_composition.study import read,save,sha

HOOK=r"""
struct PostGameCheck {
    std::vector<State> actual;
    PostGameCheck() {
        std::ifstream in(std::getenv("FOW_POSTGAME_TRUTH"));
        std::string line;
        while(std::getline(in,line)) actual.push_back(from_fen(line));
    }
    void emit(const std::vector<Candidate>& nodes,int ply,bool after) const {
        const State& truth=actual.at(ply);
        bool placement=false,full=false;
        for(const auto& n:nodes) {
            placement |= n.board.colors==truth.colors && n.board.pieces==truth.pieces;
            full |= n.board==truth;
        }
        std::cerr<<ply<<" "<<after<<" "<<nodes.size()<<" "<<placement<<" "<<full<<"\n";
    }
};
"""


def instrument(source,binary):
    text=SOURCE.read_text()
    replacements=[('#include "sighting_recovery.cpp"','#include <fstream>\n#include "sighting_recovery.cpp"'),
                  ("void retain(",HOOK+"\nvoid retain("),("Guide guide(f,guided);","Guide guide(f,guided); PostGameCheck postgame;"),
                  ("retain(candidates,limit,active);","postgame.emit(candidates,depth,false); retain(candidates,limit,active); postgame.emit(candidates,depth,true);")]
    for before,after in replacements:
        assert text.count(before)==1;text=text.replace(before,after)
    source.write_text(text)
    subprocess.run(["c++","-std=c++17","-O3","-I",str(SOURCE.parent),str(source),"-o",str(binary)],check=True)


def run_case(task):
    c,r,binary,temp=task
    frames=read(ROOT/c["source"]/"replay.json")["frames"]
    b=FowBoard()
    fens=[b.fen(promoted=True,en_passant="fen")]
    for t in range(1,c["end"]+1):
        b.push_uci(frames[t]["move"]);fens.append(b.fen(promoted=True,en_passant="fen"))
    truth=temp/(digest(c["id"])+".fen");truth.write_text("\n".join(fens)+"\n")
    result={}
    for name in ("unguided","guided"):
        rec=r["arms"][name]["initial"]
        initial=c["initial"];n=c["end"]
        lines=[f"{int(c['side']=='white')} {int(name=='guided')} 120 {int(digest(c['id'])[:16],16)} {n} 1 0 -1",
               *initial["views"],*initial["own"],*c["roots"],"0"]
        p=subprocess.run([str(binary)],input="\n".join(lines)+"\n",text=True,capture_output=True,check=True,
                         env=dict(os.environ,FOW_POSTGAME_TRUTH=str(truth)))
        terminal=p.stdout.splitlines()[1:]
        actual=[dict(parent=int(row.split()[0]),fen=" ".join(row.split()[1:7]),moves=row.split()[7:]) for row in terminal]
        # Replaying after seeing truth must reproduce the independently sealed Linux answers exactly.
        assert not rec["interrupted"] and actual==rec["witnesses"],(c["id"],name)
        layers=[]
        for line in p.stderr.splitlines():
            ply,after,count,placement,exact=map(int,line.split())
            if not after: layers.append(dict(ply=ply,generated=count,couldContainTruth=bool(placement),generatedExact=bool(exact)))
            else:
                assert layers[-1]["ply"]==ply
                layers[-1].update(kept=count,containsTruth=bool(placement),containsExact=bool(exact))
        first=next((x for x in layers if not x["containsTruth"]),None)
        result[name]=dict(firstLostPly=first["ply"] if first else None,
                          discardedAtSelection=bool(first and first["couldContainTruth"]),layers=layers)
    return dict(id=c["id"],side=c["side"],onset=c["end"],arms=result)


def main(dataset,output):
    receipt=read(dataset/"review.json")
    assert sha(dataset/"sealed.json")==receipt["sealed"] and sha(dataset/"cases.json")==receipt["inputs"]
    cases={c["id"]:c for c in read(dataset/"cases.json")}
    assert all(c["begin"]==0 for c in cases.values())
    rows=read(dataset/"sealed.json")
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp);binary=path/"postgame"
        instrument(path/"audit.cpp",binary)
        with ThreadPoolExecutor(max_workers=4) as workers:
            records=list(workers.map(run_case,[(cases[r["id"]],r,binary,path) for r in rows]))
    totals={}
    for mode in ("unguided","guided"):
        sub=[r["arms"][mode] for r in records]
        lost=[r["firstLostPly"] for r in sub if r["firstLostPly"] is not None]
        totals[mode]=dict(games=len(sub),lost=len(lost),discardedAtSelection=sum(r["discardedAtSelection"] for r in sub),
                          medianFirstLostPly=median(lost) if lost else None)
    output.mkdir(exist_ok=False)
    save(output/"review.json",dict(sealedSource=receipt["sealed"],frozenCode=sha(SOURCE),totals=totals,records=records))
    print(totals)


if __name__=="__main__":
    p=argparse.ArgumentParser();p.add_argument("dataset",type=Path);p.add_argument("output",type=Path)
    a=p.parse_args()
    with compute_slot("locate initial true placement loss after sealed Linux recovery replay"):
        main(a.dataset,a.output)
