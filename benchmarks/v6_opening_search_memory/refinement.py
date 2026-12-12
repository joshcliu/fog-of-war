"""Same prepared roots, two offline search budgets, future White observations held out."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

from benchmarks.v6_opening_search_memory import lineage

COHORTS = ("phase-clock-50", "white-opening-replication")


def run(study, output):
    output.mkdir(exist_ok=False)
    sources = output/"sources"
    sources.mkdir()
    for name in ("lineage_index.hpp", "lineage.cpp", "refine.cpp", "lineage.py", "refinement.py"):
        shutil.copyfile(Path(__file__).with_name(name), sources/name)
    engine = Path("reference/assets/stockfish14").resolve()
    original, refined = [(output/name).resolve() for name in ("lineage","refine")]
    for exe in (original,refined):
        subprocess.run(["c++","-O3","-std=c++17","-pthread","-I",study/"sources",sources/(exe.name+".cpp"),
                        "-o",exe],check=True)
    by_view = [line.split() for line in (study/"lookup.txt").read_text().splitlines()]
    config = lineage.read(study/"protocol.json")
    parent = lineage.read(Path(config["textWorker"])/"protocol.json")
    panel = {r["view"]:r for line in (Path(parent["parent"])/"panel.jsonl").read_text().splitlines()
             if (r:=json.loads(line))["kind"]=="reply"}
    games=list(lineage.archives(COHORTS))
    assert len(games)==50 and len({g for g,_,_ in games})==50
    base = lineage.analyze(study,original,panel,games)
    results = {"original":base}
    engine_hash = lineage.digest(engine)
    # Alternate budget order over the views. All future queries are read after solve.
    answers = {1:{},12:{}}
    def measure(command, queries):
        idx = next(i for i,row in enumerate(by_view) if row[2]==command[4])
        seed = 2291831000 + idx
        budgets = [1,12] if idx%2==0 else [12,1]
        for budget in budgets:
            receipt = output/f"view-{idx}-{budget}s.json"
            argv = [refined,*command[1:],engine,str(budget),str(seed)]
            proc = subprocess.run(argv,input=queries,capture_output=True,text=True,timeout=180)
            if proc.returncode:
                raise RuntimeError(f"view {idx}, {budget} seconds: {proc.stderr[-1000:]}")
            head,*coverage = proc.stdout.splitlines()
            work=json.loads(head)
            answers[budget][idx] = coverage
            receipt.write_text(json.dumps(dict(**work,seed=seed,budget=budget,query=queries.splitlines(),
                                                coverage=coverage),indent=2))
        return answers[1][idx]
    results["oneSecond"]=lineage.analyze(study,refined,panel,games,measure)
    def saved(command, queries):
        idx=next(i for i,row in enumerate(by_view) if row[2]==command[4])
        assert lineage.read(output/f"view-{idx}-12s.json")["query"] == queries.splitlines()
        return answers[12][idx]
    results["twelveSeconds"]=lineage.analyze(study,refined,panel,games,saved)
    def turn_four(which):
        return {g["game"]:r["subtree"]>0 for g in results[which]["games"] for r in g["trace"] if r["turn"]==4}
    short,long = turn_four("oneSecond"),turn_four("twelveSeconds")
    assert short.keys()==long.keys()
    gained=sum(long[g] and not short[g] for g in short)
    lost=sum(short[g] and not long[g] for g in short)
    passed=len(short)>=5 and gained>=3 and lost==0
    result=dict(cohorts=COHORTS,engineHash=engine_hash,probeHash=lineage.digest(refined),eligible=len(short),
                turnFourGained=gained,turnFourLost=lost,passed=passed,arms=results)
    (output/"result.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps({k:v for k,v in result.items() if k!="arms"}))


if __name__=="__main__":
    run(Path(sys.argv[1]),Path(sys.argv[2]))
