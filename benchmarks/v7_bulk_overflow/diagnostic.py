"""Replay submitted v7 at four real cap crossings and compare compatible boards exactly."""
from pathlib import Path
import json
import shutil
import statistics
import subprocess
import tempfile
from benchmarks.v6_compact_reserve import study as reference
from benchmarks.v6_live_forks.controller import replace
from benchmarks.compute_slot import compute_slot

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
FROZEN=ROOT/"results/sketch5-v6-tactical-sampler-games-2026-11-21-v1/sources/belief.cpp"
def update(body):
    body=replace(body,"struct Pool {",(HERE/"select.inc").read_text()+"\nstruct Pool {")
    return replace(body,"for(const auto& state:next)sample.offer(state);","seed_bulk(sample,next);")
def build(src,out):
    # Reuse the format, RSS counter and native codec checks of the cold-reserve experiment.
    functions=(ROOT/"benchmarks/v6_compact_reserve/probe.cpp").read_text()
    functions=functions[:functions.index("void check_codec")]
    (out/"probe.cpp").write_text(src+functions+(HERE/"probe.inc").read_text())
    subprocess.run(["c++","-std=c++17","-O3",out/"probe.cpp","-o",out/"probe"],check=True)
def run():
    out=ROOT/"results/local-v7-bulk-overflow-2026-11-22-v1"
    out.mkdir(exist_ok=False)
    shutil.copyfile(HERE/"diagnostic.json",out/"protocol.json")
    baseline=FROZEN.read_text()
    for arm,src in (("v7",baseline),("bulk",update(baseline))):
        (out/arm).mkdir()
        build(src,out/arm)
    plan=json.loads((ROOT/"results/local-v6-cold-reserve-2026-11-20-v1/protocol.json").read_bytes())
    rows=[]
    with tempfile.TemporaryDirectory() as tmp:
        for i,c in enumerate(plan["cases"]):
            order=("v7","bulk","bulk","v7") if i%2==0 else ("bulk","v7","v7","bulk")
            for arm in order:
                target=Path(tmp)/"ordered-worlds.bin"
                r=subprocess.run([out/arm/"probe",c["side"],str(c["salt"]),target],
                    input=reference.transcript(c),text=True,capture_output=True,check=True,timeout=260)
                data=json.loads(r.stdout)
                assert data["active"]==data["reserve"]==262144 and target.stat().st_size==93*524288
                data.update(case=c["id"],arm=arm,orderedSha=reference.checksum(target))
                rows.append(data)
                with (out/"closed.jsonl").open("a") as f:f.write(json.dumps(data)+"\n")
                print(c["id"],arm,round(data["seconds"],2),flush=True)
    summaries=[]
    for c in plan["cases"]:
        rr=[r for r in rows if r["case"]==c["id"]]
        assert len({(r["orderedSha"],r["children"],r["updates"]) for r in rr})==1
        pairs={a:[r for r in rr if r["arm"]==a] for a in ("v7","bulk")}
        times={a:statistics.mean(r["seconds"] for r in g) for a,g in pairs.items()}
        rss={a:max(r["rss"] for r in g) for a,g in pairs.items()}
        summaries.append(dict(case=c["id"],seconds=times,ratio=times["bulk"]/times["v7"],rssRatio=rss["bulk"]/rss["v7"]))
    ratio=sum(c["seconds"]["bulk"] for c in summaries)/sum(c["seconds"]["v7"] for c in summaries)
    result=dict(cases=summaries,pooledTimeRatio=ratio,passes=ratio<=.85 and all(c["ratio"]<=1.05 and c["rssRatio"]<=1.2 for c in summaries),
                source=reference.checksum(FROZEN),orderedWorldsCompared=524288*4)
    reference.save(out/"result.json",result)
    print(result,flush=True)
if __name__=="__main__":
    with compute_slot("Qualify exact bulk spill on archived v7-compatible private prefixes"):run()
