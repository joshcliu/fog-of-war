"""Seal private clock challenges and full-search choices before testing the backup."""
from concurrent.futures import ProcessPoolExecutor
from hashlib import sha256
import json
from pathlib import Path
import sys
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.strategic_options.history_plans import HERE, root_weights, tracker, weighted_solver
from benchmarks.strategic_options.policy import Options
from benchmarks.strategic_options.survey import model_paths
from benchmarks.submission_composition.study import read, save, sha

DESIGN = HERE / "parallel-reserve-design.json"
LOCAL = ROOT / "results/local-parallel-reserve-2026-11-17-v1"
LIBRARY = ROOT / "results/local-history-reply-throughput-2026-11-17-v1/reply-throughput.so"
KEYS = ("move", "source", "error", "ply", "endpoint", "digest", "roots", "kingGuard")


class CompareAlternatives(Exception):
    pass


def stop_at_comparison(*args):
    raise CompareAlternatives


def sample_game(spec):
    folder = ROOT / spec["folder"]
    seat = spec["side"]
    frames = read(folder / "replay.json")["frames"]
    views = [f[seat] for f in frames]
    # Selection stops at the first call to evaluate a candidate action. No
    # alternative-action value, chosen action or game result can select a case.
    model = Options(LIBRARY, *model_paths())
    prior = tracker(seat=="white")
    previous, used, rows = -1, set(), []
    for row in map(json.loads, (folder/(spec["role"]+".jsonl")).read_text().splitlines()):
        ply = row["ply"]
        if ply>95: break
        for v in views[previous+1:ply+1]: prior.observe(v)
        previous = ply
        window = (ply-16)//20
        if window<0 or window in used or not 8<=len(row["roots"])<=32: continue
        solver = weighted_solver(model,root_weights(prior,row["roots"]))
        solver.evaluate = stop_at_comparison
        try:
            solver.decide(row,views[ply],monotonic()+8.)
        except CompareAlternatives:
            assert row["move"]==frames[ply+1]["move"] and row["ply"]%2==int(seat=="black")
            rows.append(dict(**spec, views=views[:ply+1], row={k:row[k] for k in KEYS}))
            used.add(window)
            if len(rows)==2: break
    return rows


def reference(case):
    row=case["row"]
    prior=tracker(case["side"]=="white")
    for v in case["views"]: prior.observe(v)
    engine=weighted_solver(Options(LIBRARY,*model_paths()),root_weights(prior,row["roots"]))
    report, _=engine.decide(row,case["views"][-1],monotonic()+12.)
    assert report["reason"] in ("changed","ordinary preferred")
    return dict(move=report["move"], reason=report["reason"], values=report["values"])


def main():
    design=read(DESIGN)
    LOCAL.mkdir(exist_ok=False)
    save(LOCAL/"design.json",design)
    fit=[g for g in read(ROOT/"results/sketch5-conditional-king-2026-11-17-v1/protocol.json")["games"] if g["split"]=="fit"]
    fit_openings={g["opening"] for g in fit}
    seeds={int(g["family"].rsplit("/",1)[1]) for g in fit}
    previous=(ROOT/"results/local-history-plans-package-2026-11-17-v1/private-fixtures.json",
              ROOT/"results/local-fresh-reply-plans-2026-11-17-v1/private-fixtures.json")
    openings={r["opening"] for file in previous for r in read(file)}
    seeds.update(r["seed"] for r in read(previous[1]))
    earlier=ROOT/"results/local-history-weighted-strategic-plans-2026-11-17-v1"
    seeds.update(read(earlier/name)["seed"] for name in read(earlier/"sealed.json"))
    supply=[]
    inputs=[DESIGN,Path(__file__),LIBRARY,*previous]
    for name in design["sources"]:
        study=ROOT/"results"/name
        plan=read(study/"protocol.json")
        release=plan["labels"]["release"]
        assert (study/"independent-review.json").exists() and release.startswith("Fogitos v5")
        for g in plan["games"]:
            if g["stage"]!="population" or g["seed"] in seeds: continue
            if name.startswith("sketch5-wide-refine-confirm"):
                role, side = "opponent", ("black" if g["color"]=="white" else "white")
            elif g["arm"]=="release":
                role, side = "candidate", g["color"]
            else: continue
            folder=study/g["arm"]/g["id"]/"game"
            replay=read(folder/"replay.json")
            assert read(folder/(role+".launch.json"))["candidate"]==replay[side]==release
            moves=[f["move"] for f in replay["frames"][1:17]]
            opening=" ".join(moves[:8])
            if len(moves)<16 or opening in openings or sha256(" ".join(moves).encode()).hexdigest() in fit_openings: continue
            supply.append(dict(folder=str(folder.relative_to(ROOT)), game=g["id"], seed=g["seed"],
                               side=side, role=role, opening=opening))
            inputs.extend([folder/"spec.json",folder/"replay.json",folder/(role+".jsonl"),folder/(role+".launch.json")])
    supply.sort(key=lambda g:sha256(("parallel-reserve-v1/"+g["folder"]).encode()).digest())
    with ProcessPoolExecutor(max_workers=6) as pool:
        by_game=list(pool.map(sample_game,supply))
    cases=[group[i] for i in range(2) for group in by_game if len(group)>i][:80]
    assert len({(r["folder"],r["row"]["ply"]) for r in cases})==len(cases)
    save(LOCAL/"supply.json",dict(games=len(supply),proposals=sum(map(len,by_game)),selected=len(cases)))
    save(LOCAL/"private.json",cases)
    assert len(cases)>=32 and len({r["seed"] for r in cases})>=16
    with ProcessPoolExecutor(max_workers=6) as pool:
        gold=list(pool.map(reference,cases))
    save(LOCAL/"reference.json",gold)
    save(LOCAL/"provenance.json",{str(f.relative_to(ROOT)):sha(f) for f in inputs})
    print("Sealed",len(cases),"cases,",len({c["seed"] for c in cases}),"seeds,",
          sum(g["move"]!=c["row"]["move"] for c,g in zip(cases,gold,strict=True)),"reference changes.")


if __name__=="__main__":
    with compute_slot("seal new Linux replay panel and candidate first moves"):
        main()
