"""Isolate search allocation from changes to the modeled opponent's strategy."""
from collections import Counter
from hashlib import sha256
import os
from pathlib import Path
from statistics import mean
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from benchmarks.v7_information_cost import first_actionable as corpus, sighting_forecast as forecast, sighting_build

data,base=corpus.data,forecast.data
OUT=data.ROOT/"results/local-v7-sighting-allocation-2026-11-22-v1"
DESIGN=dict(question="When v7 could see the same opportunity as its opponent, can reallocating expansion alone improve what v7 predicts, with every modeled opponent free to play any strategy?",
    cohort="Archive v25 only. First 200 games by salted ID hash, independent of results. For each responder team (Greek Gift/other) and color, first six distinct games with an unambiguous newly visible best cheap capture in the first 24 plies. Choose first opportunity per seat, exclude repeated four-ply opening prefixes within each stratum, never reuse games. If 24 cannot be enrolled, stop and report available counts.",
    treatment="Two modes of the same instrumented native executable at 24 passes plus ordinary settlement. Off parity checked against source release. Enabled mode uses identical opportunity-guided expansion as the original response study and makes zero changes to the opposing solver's free strategy. After selection, log forecast cells. V7 acts on the private history of the seat whose move created the opportunity. Score actual response afterward. Alternate variant running order.",
    gate="Across 24 agreements with the enrollment criteria: gain at least four forecastable cases (at least half cell mass expanded); at least .02 mean improvement in binary Brier over all 24 cases; at most .02 loss increase on positions covered in BOTH arms when any. Missing forecasts receive the same uniform-legal-menu probability in either arm. Need no protocol or parity errors. No tournament games based on a forecast score alone; qualify first on private move forks at full game clocks. Failure closes this exact allocation rule.")


def select():
    selection=base.read(data.CACHE.parent/"selection.json")
    refs={r["id"]:r for r in base.read(data.CACHE)["games"]}
    group=[r for r in selection if r[("white" if r["white"]=="Greek Gift" else "black")+"Version"]==25]
    group.sort(key=lambda r:sha256(("v7-allocation-only|"+r["id"]).encode()).digest())
    panel=Counter()
    seen=set()
    rows=[]
    for r in group[:200]:
        spec=refs[r["id"]]
        game=data.decode(data.ROOT/spec["path"])
        assert base.hash_file(data.ROOT/spec["path"])==spec["sha256"]
        prefix=tuple(f["move"] for f in game["frames"][1:5])
        for seat in ("white","black"):
            stratum=(r[seat]=="Greek Gift",seat)
            if panel[stratum]>=6 or (stratum,prefix) in seen: continue
            event=corpus.enroll(game,seat).get("newly seen")
            if not event or event["ply"]>24: continue
            rows.append(dict(id=r["id"],version=25,responder=seat,team=r[seat],ply=event["ply"],
                             path=spec["path"],hash=spec["sha256"],seed=2728080001+len(rows),
                             uniform=event["uniform"],prefix=list(prefix)))
            panel[stratum]+=1
            seen.add((stratum,prefix))
            break
        if len(rows)==24: break
    assert len({r["id"] for r in rows})==len(rows)
    return rows


def build(tmp):
    reference,pins=forecast.forks.prepare_engine()
    manifest=base.read(data.ROOT/"submission/selected/current.json")
    assert manifest["sha256"]==pins["archive"]
    src=tmp/"original"
    src.mkdir()
    with ZipFile(data.ROOT/manifest["archive"]) as z:
        for name in z.namelist():
            if name.startswith("native/") and not name.endswith("/"):
                (src/Path(name).name).write_bytes(z.read(name))
    # Compile the already audited expansion treatment, remove only the policy intervention.
    sighting_build.build(src,tmp)
    h=tmp/"sources/search.hpp"
    text=base.replace(h.read_text(),"if (sighting_on && info->player != me && node->trail->previous)",
                      "if (false && sighting_on && info->player != me && node->trail->previous)")
    marker='m.set("positions",belief.states.size());'
    h.write_text(base.replace(text,marker,(forecast.HERE/"sighting_forecast.inc").read_text()+marker))
    probe=tmp/"allocation-probe"
    subprocess.run(["c++","-O3","-std=c++17","-pthread",tmp/"sources/brain.cpp","-o",probe],check=True)
    base.save(OUT/"build.json",dict(release=manifest["sha256"],native=base.hash_file(reference),
              experimental=base.hash_file(probe),header=base.hash_file(h),runner=base.hash_file(Path(__file__))))
    return probe,reference


def run():
    OUT.mkdir()
    base.save(OUT/"protocol.json",DESIGN)
    rows=select()
    base.save(OUT/"roster.json",rows)
    if len(rows)<24:
        base.save(OUT/"result.json",dict(passes=False,stage="enrollment",cases=len(rows)))
        print("enrolled",len(rows),flush=True)
        return
    pairs=[]
    with TemporaryDirectory() as tmp:
        probe,reference=build(Path(tmp))
        for i,row in enumerate(rows):
            cases={}
            for mode in ((0,1) if i%2==0 else (1,0)):
                os.environ["FOGITOS_SIGHTING"]=str(mode)
                cases[mode]=forecast.inspect(row,probe,reference,not mode and i in (0,6,12,18))
            assert cases[0]["accepted"]==cases[1]["accepted"]
            for mode in (0,1):
                r=cases[mode]
                r["scorable"]=r["coverage"]>=.5
                r["loss"]=((r["native"] if r["scorable"] else row["uniform"])-r["accepted"])**2
            base.save(OUT/(row["id"]+".json"),cases)
            pairs.append(cases)
    scored=[sum(p[m]["scorable"] for p in pairs) for m in (0,1)]
    loss=[mean(p[m]["loss"] for p in pairs) for m in (0,1)]
    common=[p for p in pairs if all(p[m]["scorable"] for m in (0,1))]
    common_diff=mean(p[1]["loss"]-p[0]["loss"] for p in common) if common else None
    result=dict(stage="finished",cases=len(rows),scored=scored,loss=loss,common=len(common),commonLossChange=common_diff,
                passes=scored[1]-scored[0]>=4 and loss[0]-loss[1]>=.02 and (not common or common_diff<=.02))
    base.save(OUT/"result.json",result)
    print(result,flush=True)


if __name__=="__main__":
    with data.compute_slot("Evaluate opportunity-directed expansion with a fully free opponent"):
        run()
