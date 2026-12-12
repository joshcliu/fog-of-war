"""Compare the ordered v6 pools after each private update, including full-size Linux cases."""
import json
from pathlib import Path
import shutil
import statistics
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.belief_replay_cost.study import private_wire
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock import study as shared
from benchmarks.v6_observation_filter import study as original


def build(out):
    frozen = original.BASE.read_text()
    update = frozen[frozen.index("int fb_observe("):frozen.index("int fb_move(")]
    enumeration = "if(enemy)moves(s,s.turn,[&](Move m){add(apply(s,m),true,!pool.side);});"
    assert update.count(enumeration) == 1
    update = update.replace("int fb_observe(", "int filtered_observe(")
    update = update.replace(enumeration, (original.HERE/"enemy_moves.inc").read_text())
    probe = (original.HERE/"probe.cpp").read_text()
    for before, after in [
        ("argc != 5", "argc != 5 && argc != 7"),
        ("pool->overflow_seed = 99131", "pool->overflow_seed = argc == 7 ? std::stoull(argv[5]) : 99131"),
        ("ref.states.size()>8192", "ref.states.size()>(argc == 7 ? std::stoull(argv[6]) : 8192)"),
    ]:
        assert probe.count(before) == 1
        probe = probe.replace(before, after)
    src = out/"probe.cpp"
    src.write_text(frozen+"\nstatic uint64_t skipped;\n"+update+probe)
    subprocess.run(["c++", "-O3", "-std=c++17", src, "-o", out/"probe"], check=True)


def run(path):
    p=json.loads(path.read_text())
    for name,h in (p["hashes"]|p["remoteHashes"]).items():
        assert shared.sha(ROOT/name)==h, name
    out=ROOT/p["output"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    build(out)
    fixtures=original.boundaries(out/"probe")
    allocation=shared.hardware(p["resources"],len(p["cases"]))
    shared.bounded.LANES=allocation["lanes"]
    shared.save(out/"allocation.json", allocation)
    shared.save(out/"build.json",dict(compiler=subprocess.check_output(["c++","--version"],text=True).splitlines()[0],
                                      executable=shared.sha(out/"probe"), source=shared.sha(out/"probe.cpp"), fixtures=fixtures))
    def one(c,lane):
        if c["panel"]=="expensive":
            transcript,_,_=private_wire(c)
            ops=[x for x in transcript.splitlines() if x not in ("last","turn")]
        else:
            ops=original.private_ops(ROOT/c["path"], c["side"])
        cmd=[out/"probe",c["side"],"4000000","262144",str(c["orderIndex"]),str(c["nativeSeed"]),str(c["maxParents"])]
        d=out/c["id"]
        result=shared.bounded.run_logged(cmd,d,lane,input_text="\n".join(ops)+"\n",timeout=1800)
        if result["returncode"]:
            raise RuntimeError((d/"stderr.txt").read_text()[-1500:] or str(result))
        data=[line.split() for line in (d/"stdout.txt").read_text().splitlines()]
        enemy=[r for r in data if int(r[0])]
        assert enemy and all(int(r[-1])==0 for r in data)
        if c["panel"]=="expensive":
            assert len(data)==sum(len(x)==64 for x in ops), "Expensive stream truncated"
        return dict(id=c["id"],panel=c["panel"],ok=True,updates=len(data),enemy=len(enemy),
                    peakParents=max(int(r[1]) for r in enemy),maxOverflow=max(int(r[5]) for r in enemy),
                    original=sum(float(r[6]) for r in enemy),filtered=sum(float(r[7]) for r in enemy),
                    skipped=sum(int(r[3]) for r in enemy),generated=sum(int(r[2]) for r in enemy))
    def publish(row):
        with (out/"completed.jsonl").open("a") as f: print(json.dumps(row),file=f)
        print(row.get("id"),row.get("error",""),flush=True)
    rows=shared.schedule(p["cases"],allocation["lanes"],one,publish)
    assert len(rows)==len(p["cases"]) and all(r["ok"] for r in rows)
    def group(label):
        rs=[r for r in rows if r["panel"]==label]
        a=sum(r["original"] for r in rs)
        b=sum(r["filtered"] for r in rs)
        return dict(streams=len(rs),updates=sum(r["updates"] for r in rs),peakParents=max(r["peakParents"] for r in rs),
                    overflowsObserved=sum(r["maxOverflow"]>0 for r in rs),originalSeconds=a,filteredSeconds=b,
                    reduction=1-b/a,medianReduction=statistics.median(1-r["filtered"]/r["original"] for r in rs))
    ordinary=group("ordinary"); expensive=group("expensive")
    shared.save(out/"summary.json",dict(ordinary=ordinary,expensive=expensive,fixtures=fixtures,
        passed=ordinary["reduction"]>0 and expensive["reduction"]>=.05 and expensive["medianReduction"]>0))

if __name__=="__main__":
    with compute_slot("Fogitos v6 exact filter Linux comparison"):
        run(Path(sys.argv[1]))
