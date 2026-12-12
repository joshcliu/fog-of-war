"""Profile the final opponent observation on four frozen, authenticated histories."""
from contextlib import redirect_stdout
import gzip
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import tempfile
from zipfile import ZipFile

from benchmarks.compute_slot import compute_slot
from benchmarks.v7_compiled_view.study import ROOT

HERE = Path(__file__).resolve().parent
PLAN = ROOT / "benchmarks/plans/sketch5-v6-belief-parallel-probe-2026-11-21-v1.json"
REFERENCE = ROOT / "results/local-v7-compiled-private-view-2026-11-22-v1"


def patch(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"Expected one source match for {old!r}")
    return text.replace(old, new)


def instrument(source):
    source = '#include <iostream>\n#include <iomanip>\n' + source
    marker = 'extern "C" {'
    source = patch(source, marker, (HERE / "profile.cpp").read_text() + marker)
    source = patch(source, "if(sampling){sample.offer(child);return;}", """
            if(profile.active) ++profile.accepted;
            if(sampling){
                if(profile.active && timeSample(profile.afterOverflow++)){
                    const auto t=Clock::now(); sample.offer(child);
                    profile.offerSeconds+=std::chrono::duration<double>(Clock::now()-t).count();
                    ++profile.offersTimed;
                }else sample.offer(child);
                return;
            }""")
    source = patch(source, "next.insert(child);", """
            if(profile.active && timeSample(profile.beforeOverflow++)){
                const auto t=Clock::now(); next.insert(child);
                profile.insertSeconds+=std::chrono::duration<double>(Clock::now()-t).count();
                ++profile.insertsTimed;
            }else next.insert(child);""")
    source = patch(source, "for(const auto& state:next)sample.offer(state);", """
                const auto transitionStart=Clock::now();
                for(const auto& state:next)sample.offer(state);""")
    return patch(source, "sampling=true;", """
                sampling=true;
                if(profile.active) profile.transitionSeconds+=
                    std::chrono::duration<double>(Clock::now()-transitionStart).count();""")


def collect():
    release = json.loads((ROOT / "benchmarks/v7_compiled_view/protocol.json").read_text())
    plan = json.loads(PLAN.read_text())
    with ZipFile(ROOT / release["archive"]) as archive:
        original = archive.read("native/belief.cpp")
    assert hashlib.sha256(original).hexdigest() == release["beliefSha256"]
    driver = (ROOT / "benchmarks/v6_belief_parallel/probe.cpp").read_text()
    driver = patch(driver, "(parallel?parallel_observe:fb_observe)", "fb_observe")
    driver = patch(driver, "    std::string line;", "    size_t op=0; std::string line;")
    driver = patch(driver, "        const auto start=Clock::now();", """
        profile.active=(++op==std::stoull(std::getenv("FOW_TAIL_OP")));
        if(profile.active){ if(!enemy) return 4; profile.countMenus(pool); }
        const auto start=Clock::now();""")
    driver = patch(driver, "        if(rc) throw", "        if(profile.active) profile.write();\n        if(rc) throw")
    cases = []
    with tempfile.TemporaryDirectory() as directory:
        directory = Path(directory)
        src, binary = directory / "probe.cpp", directory / "probe"
        src.write_text(instrument(original.decode()) + driver)
        subprocess.run(["c++", "-O3", "-std=c++17", src, "-o", binary], check=True)
        for number, case in enumerate(plan["cases"]):
            folder = ROOT / case["folder"]
            for name in ("spec.json", "replay.json.gz"):
                path = folder / name
                assert hashlib.sha256(path.read_bytes()).hexdigest() == plan["remoteHashes"][str(path.relative_to(ROOT))]
            frames = json.load(gzip.open(folder / "replay.json.gz", "rt"))["frames"]
            side = case["side"]
            events = []
            for ply, frame in enumerate(frames[:-1]):
                events.append(frame[side])
                if ply % 2 == int(side == "black"):
                    if ply // 2 + 1 == case["turn"]:
                        break
                    events.append("move " + frames[ply + 1]["move"])
            seed = json.loads((folder / "spec.json").read_text())[side + "Seed"]
            trial = subprocess.run([binary, "serial", side, str(seed)], text=True,
                    input="\n".join(events) + "\n", capture_output=True, check=True,
                    env={**os.environ, "FOW_TAIL_OP": str(len(events))})
            rows = [line.split() for line in trial.stdout.splitlines()]
            control = next((REFERENCE / str(number)).glob("*-off.txt"))
            expected = [line.split()[2:] for line in control.read_text().splitlines()]
            assert [row[2:] for row in rows] == expected and len(rows) == len(events)
            accepted, before, inserts, insert_time, after, offers, offer_time, transfer, parents, sliders, menus = trial.stderr.split()
            assert int(accepted) == int(before) + int(after)
            last = rows[-1]
            cases.append(dict(game=folder.name, side=side, turn=case["turn"], verifiedOperations=len(rows),
                parentBoards=int(last[4]), generated=int(last[10]), acceptedEvents=int(accepted), uniqueRetained=int(last[5]),
                reserveRetained=int(last[7]), seconds=float(last[0]), peakRssBytes=int(last[1]),
                preOverflowInsertCalls=int(before), sampledInsertCalls=int(inserts),
                insertSecondsEstimate=int(before)*float(insert_time)/max(1,int(inserts)),
                postOverflowOffers=int(after), sampledOfferCalls=int(offers),
                offerSecondsEstimate=int(after)*float(offer_time)/max(1,int(offers)), transferSeconds=float(transfer),
                menuSampleParents=int(parents), observedSliders=int(sliders), distinctSliderMenus=int(menus)))
    return dict(host=platform.platform(), sourceSha=release["beliefSha256"], cases=cases)


if __name__ == "__main__":
    with redirect_stdout(sys.stderr), compute_slot("frozen-v7-belief-tail-profile"):
        result = collect()
    print(json.dumps(result, indent=2))
