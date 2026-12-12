"""Compare retaining the pre-observation parents or the post-observation children."""
import gzip
import json
from pathlib import Path
import shutil
import subprocess
import sys

from benchmarks.compute_slot import compute_slot
from benchmarks.overflow_fork.family import referee
from benchmarks.submission_composition.study import read, save, sha
from benchmarks.v6_compact_reserve.endpoint_audit import ROOT, possibilities
from benchmarks.v6_live_forks.controller import replace


CAPTURE = """
    if (sampling) {
        auto began = Clock::now();
        const size_t n = pool.states.size(), keep = std::min(n, pool.spare_limit);
        std::vector<PackedBoard> buffer;
        buffer.reserve(keep);
        // Sequential random sampling without replacement, independent of live sampling.
        std::mt19937_64 gen(pool.overflow_seed ^ (pool.overflow_updates * 0x9e3779b97f4a7c15ULL));
        size_t needed = keep;
        for (size_t i = 0; i < n && needed; ++i) {
            const size_t remaining = n - i;
            if (needed == remaining || std::uniform_int_distribution<size_t>(0, remaining-1)(gen) < needed) {
                buffer.emplace_back(pool.states[i]);
                --needed;
            }
        }
        if (needed) throw std::logic_error("incomplete parent bank");
        lab_parents.swap(buffer);
        lab_packing_seconds = std::chrono::duration<double>(Clock::now()-began).count();
    }
"""


def build(plan, out):
    src = out / "sources"
    shutil.copytree(ROOT / plan["sources"], src)
    cpp = src / "belief.cpp"
    original = cpp.read_text()
    begin, end = original.index("static int packed_observe("), original.index("int fb_observe(")
    packed = replace(original[begin:end], "pool.states.swap(committed);", CAPTURE + "\n    pool.states.swap(committed);")
    decls = "static std::vector<PackedBoard> lab_parents;\nstatic double lab_packing_seconds = 0.;\n"
    cpp.write_text("#include <random>\n" + original[:begin] + decls + packed + original[end:])
    source = src / "precompression_probe.cpp"
    shutil.copyfile(Path(__file__).with_name(source.name), source)
    subprocess.run(["c++", "-O3", "-std=c++17", "-pthread", str(source), "-o", str(out / "probe")], check=True)


def private_case(case, plan, out):
    old = read(ROOT / plan["priorOutput"] / (case["id"] + "-private.json"))["siblings"]
    first = "parents" if case["firstMode"] == "siblings" else "children"
    args = [out/"probe", case["side"], str(case["nativeSeed"]), str(old["allowed"]), first]
    proc = subprocess.run(args, input=(ROOT/case["wire"]).read_text(), capture_output=True, text=True, timeout=420)
    (out/(case["id"]+".stderr")).write_text(proc.stderr)
    proc.check_returncode()
    answers = [json.loads(line) for line in proc.stdout.splitlines()]
    assert len(answers) == 2 and {a["mode"] for a in answers} == {"parents", "children"}
    rows = {a["mode"]: a for a in answers}
    assert all(a["ownTurn"] == case["decision"] and len(set(a["fens"])) == len(a["fens"]) <= 256 for a in answers)
    assert rows["parents"]["operations"] == rows["children"]["operations"] + 1
    assert rows["parents"]["anchor"] == min(491520, rows["parents"]["beforeSize"])
    rows["allowance"] = old["allowed"]
    save(out/(case["id"]+"-private.json"), rows)


def audit(case, out):
    with gzip.open((ROOT / case["receipt"]).parent / "replay.json.gz", "rt") as f:
        frames = json.load(f)["frames"]
    side = case["side"]
    ply = (case["decision"]-1)*2 + int(side=="black")
    real = referee.FowBoard()
    for frame in frames[1:ply+1]:
        real.push_uci(frame["move"])
    fen = real.fen(en_passant="fen", promoted=True)
    follow = [(frames[i+1]["move"], frames[i+1][side], frames[i+2][side])
              for i in (ply, ply+2) if i+3 < len(frames)]
    data = read(out / (case["id"]+"-private.json"))
    row = dict(id=case["id"], split=case["split"], futureTurns=len(follow), modes={})
    for mode in ("children", "parents"):
        arm = data[mode]
        boards = arm["fens"]
        assert all(referee.observation(referee.FowBoard(b), side=="white") == frames[ply][side] for b in boards)
        path = possibilities(boards, follow, side=="white")
        assert all(possibilities([fen], follow, side=="white"))
        row["modes"][mode] = dict(boards=len(boards), exact=fen in boards, follow=path,
                                  sustained=len(path)==2 and path[-1]>0, seconds=arm["seconds"],
                                  timingOK=arm["seconds"] <= data["allowance"]+.025,
                                  bytesOK=arm["payloadBytes"] <= 491520*50, before=arm["beforeSize"],
                                  roots=arm["anchor"], visited=arm["rootsVisited"], packing=arm["allPackingSeconds"])
    return row


def run(path):
    p = read(path)
    for name, pin in p["pins"].items():
        if sha(ROOT/name)!=pin:
            raise ValueError("changed input " + name)
    out=ROOT/p["output"]
    out.mkdir(exist_ok=False)
    save(out/"protocol.json",p)
    try:
        build(p,out)
        save(out/"build.json",dict(sha256=sha(out/"probe"),compiler=subprocess.check_output(["c++","--version"],text=True).splitlines()[0]))
        cases=read(ROOT/p["priorPlan"])["cases"]
        for case in cases:
            private_case(case,p,out)
            print("closed",case["id"],flush=True)
        rows=[audit(c,out) for c in cases]
        counts={}
        for split in ("development","held-out"):
            group=[r for r in rows if r["split"]==split]
            counts[split]={}
            for metric in ("boards","exact","sustained"):
                old=[bool(r["modes"]["children"][metric]) for r in group]
                new=[bool(r["modes"]["parents"][metric]) for r in group]
                counts[split][metric]=dict(children=sum(old),parents=sum(new),
                                           gained=sum(b and not a for a,b in zip(old,new,strict=True)),
                                           lost=sum(a and not b for a,b in zip(old,new,strict=True)))
        checks=all(v["bytesOK"] and v["timingOK"] for r in rows for v in r["modes"].values())
        gains=counts["held-out"]["sustained"]
        qualifies=checks and gains["gained"]>=2 and gains["lost"]==0 and counts["held-out"]["exact"]["lost"]==0
        save(out/"summary.json",dict(counts=counts,invariants=checks,qualifiesFreshReplication=qualifies,cases=rows))
        print(counts,qualifies,flush=True)
    except BaseException as err:
        save(out/"failure.json",dict(error=repr(err)))
        raise


if __name__=="__main__":
    with compute_slot("Paired v6 precompression parent and child reserve"):
        run(Path(sys.argv[1]))
