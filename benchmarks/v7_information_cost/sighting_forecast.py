"""Score what frozen v7 actually predicts when a rival can see a new cheap capture."""
from hashlib import sha256
from pathlib import Path
import os
from statistics import mean
import subprocess
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from benchmarks.public_policy.private_stream import export_actor
from benchmarks.v7_information_cost import first_actionable as corpus, clock_cost_forks as forks
from benchmarks.v7_information_cost import private_move_order as earlier, sighting_local

data, study = earlier.base, earlier.study
HERE=Path(__file__).parent
OUT=data.ROOT/"results/local-v7-native-sighting-forecast-2026-11-22-v1"
DESIGN=dict(question="Does frozen v7 already anticipate the capture? Score native opponent predictions before interpreting a global 25% mixture.",
            enrollment="Using the completed public behavior study, take four distinct games per version 27/29 and responder Greek Gift/other at their first newly seen cheap capture up to ply 20. Within group sort by salted hash, no outcome, played reply or native forecast filter. A recorded observation is used only for scoring.",
            inputs="Replay frozen v7 as the player considering the move before the opponent chance. Use only that player's private transcript. Fixed 24 passes plus normal settlement. After final choice, export forecasts for all modeled focal moves over acting roots with positive native weight. Cell key consists of focal move, two successive opposing views and rival legal menu. An unexpanded leaf has no learned response. Combine matching roots by native search weights.",
            grade="Compare native versus 0.75*native+0.25 predicted capture probability using binary Brier loss when at least half the matching cell weight has an expanded, updated rival policy. Report missing cells, weight coverage and individual examples. Need 12 of 16 forecastable, at least four in each version and lower mean error in both versions to motivate the simple blend. Diagnostic only. No replacing missing games.")


def roster():
    events=data.read(corpus.OUT/"events.json")
    refs={r["id"]:r for r in data.read(corpus.OUT/"roster.json")}
    seen=set()
    rows=[]
    for version in (27,29):
        for greek in (True,False):
            group=[r for r in events if r["version"]==version and (r["team"]=="Greek Gift")==greek
                   and r["group"]=="newly seen" and r["ply"]<=20]
            group.sort(key=lambda r:sha256(("v7-sighting-forecast|"+r["game"]+r["side"]).encode()).digest())
            candidates=[r for r in group if r["game"] not in seen][:4]
            assert len(candidates)==4
            for r in candidates:
                spec=refs[r["game"]]
                rows.append(dict(id=r["game"],version=version,responder=r["side"],team=r["team"],ply=r["ply"],
                            path=spec["path"],hash=spec["sha256"],seed=2728070001+len(rows)))
                seen.add(r["game"])
    assert len(seen)==16
    return rows


def build(tmp):
    binary,pins=forks.prepare_engine()
    release=data.read(data.ROOT/"submission/selected/current.json")
    assert release["sha256"]==pins["archive"]
    with ZipFile(data.ROOT/release["archive"]) as z:
        for name in z.namelist():
            if name.startswith("native/") and not name.endswith("/"):
                (tmp/Path(name).name).write_bytes(z.read(name))
    header=tmp/"search.hpp"
    text=data.replace(header.read_text(),"struct PRM {",(HERE/"sighting.hpp").read_text()+"\nstruct PRM {")
    marker='m.set("positions",belief.states.size());'
    header.write_text(data.replace(text,marker,(HERE/"sighting_forecast.inc").read_text()+marker))
    probe=tmp/"probe"
    subprocess.run(["c++","-O3","-std=c++17","-pthread",tmp/"brain.cpp","-o",probe],check=True)
    data.save(OUT/"build.json",dict(pins=pins,probe=data.hash_file(probe),control=data.hash_file(binary),
                                    source=data.hash_file(header),runner=data.hash_file(Path(__file__))))
    return probe,binary


def inspect(row,probe,control,check_parity):
    frames=study.frames_of(row)
    t=row["ply"]-1
    side="white" if t%2==0 else "black"
    assert side!=row["responder"]
    os.environ["FOGITOS_FORECAST_PLY"]=str(t)
    def evaluate(binary):
        return dict(study.private_turns(binary,side,row["seed"],frames,t//2+1))
    trace=evaluate(probe)
    if check_parity:
        ordinary=evaluate(control)
        assert trace.keys()==ordinary.keys()
        for p in trace:
            assert all(trace[p].get(k)==ordinary[p].get(k) for k in
                       ("choice","positions","iterations","expansions","rootWorlds","strategy"))
    r=trace[t]
    # The worker has returned. Only now read the real opponent response and its private menu.
    observation=export_actor(dict(frames=frames),row["responder"],t+1)[-1]
    f=observation["features"]
    assert f["ply"]==t+1
    eligible=corpus.menu(f["view"],f["legal"],row["responder"]=="white")[0]
    peak=max(gain for _,gain in eligible.values())
    targets={m for m,(target,gain) in eligible.items() if gain==peak}
    prefix=frames[t+1]["move"]+"|"+frames[t][row["responder"]]+"|"+f["view"]+"|"
    actual_set=set(f["legal"])
    matches=[v for k,v in r.get("forecastCells",{}).items() if k.startswith(prefix)
             and set(filter(None,k[len(prefix):].split(",")))==actual_set]
    assert len(matches)<=1
    total,expanded,capture=matches[0] if matches else (0.,0.,0.)
    assert -1e-9<=capture<=expanded+1e-8 and expanded<=total+1e-8
    accepted=observation["target"] in targets
    forecast=capture/expanded if expanded>0 else None
    return dict(**row, nativeChoice=r["choice"],historicalMove=frames[t+1]["move"],actualReply=observation["target"],
                eligible=sorted(targets),accepted=accepted,reported="forecastCells" in r,cellCount=len(r.get("forecastCells",{})),
                total=total,expanded=expanded,coverage=expanded/total if total>0 else 0.,
                native=forecast,blend=.75*forecast+.25 if forecast is not None else None)


def run():
    rows=roster()
    OUT.mkdir()
    data.save(OUT/"protocol.json",DESIGN)
    data.save(OUT/"roster.json",rows)
    cases=[]
    with TemporaryDirectory() as directory:
        probe,native=build(Path(directory))
        for index,r in enumerate(rows):
            case=inspect(r,probe,native,index in (0,4,8,12))
            data.save(OUT/(r["id"]+".json"),case)
            cases.append(case)
    panels={}
    for version in (27,29):
        subset=[c for c in cases if c["version"]==version and c["coverage"]>=.5]
        errors={m:mean((c[m]-c["accepted"])**2 for c in subset) if subset else None for m in ("native","blend")}
        panels[version]=dict(scored=len(subset),loss=errors)
    scored=sum(p["scored"] for p in panels.values())
    passed=scored>=12 and all(p["scored"]>=4 and p["loss"]["blend"]<p["loss"]["native"] for p in panels.values())
    result=dict(enrolled=len(cases),positiveMatching=sum(c["total"]>0 for c in cases),panels=panels,passes=passed)
    data.save(OUT/"result.json",result)
    print(result,flush=True)


if __name__=="__main__":
    with data.compute_slot("Compare native search forecasts to held-out private opponent replies"):
        run()
