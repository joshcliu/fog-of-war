"""Read exact one-reply risks and searched continuation values at paired Linux fork origins."""
import json
from pathlib import Path
import select
import shutil
import subprocess
import sys
import time
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.paper_clock import study as shared
from benchmarks.rc1_reply_posterior.integration import replace
from benchmarks.rc1_view_forecast.study import process, read
from benchmarks.v5_deadline_reserve.player import wire


def build(out, p):
    src = out / "native"
    with ZipFile(ROOT / p["package"]) as archive:
        for name in archive.namelist():
            if name.startswith("native/"):
                archive.extract(name, out)
    header = src / "readout.hpp"
    shutil.copyfile(Path(__file__).with_name(header.name), header)
    cpp = src / "brain.cpp"
    code = replace(cpp.read_text(), "using namespace obscuro;", '#include "readout.hpp"\nusing namespace obscuro;')
    code = replace(code, '            const bool prefix=forced!="-",', '''
            std::string other;
            const auto split=forced.find('/');
            if(split!=std::string::npos){other=forced.substr(split+1);forced.resize(split);}
            const bool prefix=forced!="-",''')
    code = replace(code, "                if(prefix){\n                    if(empty", '''
                if(!other.empty() && !empty && choice!="-") {
                    m.text("unforced",choice);
                    m.fields["riskValue"]=action_readout(*bot->search,bot->belief,forced);
                    m.fields["escapeValue"]=action_readout(*bot->search,bot->belief,other);
                }
                if(prefix){
                    if(empty''')
    cpp.write_text(code)
    subprocess.run(["c++", "-std=c++17", "-pthread", "-O3", cpp, "-o", out / "brain"], check=True)
    shared.save(out/"build.json", {str(f.relative_to(out)):shared.sha(f) for f in (cpp, header, out/"brain")})


def predict(p, directory):
    case = read(directory / "private.json")
    out = ROOT / p["output"]
    trace = []
    with process(out, case, p, directory) as worker:
        for seq, request in enumerate(case["turns"], 1):
            forced = request["force"]
            if seq == len(case["turns"]):
                forced += "/" + case["escape"]
            worker.stdin.write(wire(seq, "-", forced, 1200., time.monotonic()+1800., request["views"]))
            if not select.select([worker.stdout], [], [], 240)[0]:
                raise TimeoutError("timed out rebuilding four-round decision")
            row = json.loads(worker.stdout.readline())
            assert row["choice"] == request["force"] and row["seq"] == seq and not row["overflowUpdates"]
            trace.append({k:row[k] for k in ("positions","offPathWorlds","rootWorlds","expansions","iterations","strategy")})
    risk, escape = row["riskValue"], row["escapeValue"]
    assert 0 < risk["fullExposed"] <= risk["fullWorlds"] == escape["fullWorlds"]
    assert escape["fullExposed"] == 0 and risk["roots"] == escape["roots"] == trace[-1]["rootWorlds"]
    for v in (risk, escape):
        if "adjustedValue" in v:
            q = v["searchExposure"]
            assert abs((1-q)*v["survivalValue"]-q-v["nativeValue"]) < 1e-8
            assert -1.00000001 <= v["adjustedValue"] <= 1.00000001
    eligible = "adjustedValue" in risk and "adjustedValue" in escape
    flip = eligible and escape["nativeValue"] <= risk["nativeValue"] + 1e-9 and escape["adjustedValue"] > risk["adjustedValue"] + 1e-9
    shared.save(directory/"sealed.json", dict(game=case["game"], unforced=row["unforced"], risk=risk,
                escape=escape, switch=flip, eligible=eligible, trace=trace))


def main(path):
    p = read(path)
    if len(sys.argv) > 2:
        predict(p, Path(sys.argv[2]))
        return
    out = ROOT / p["output"]
    for f, digest in (p["hashes"] | p["remoteHashes"]).items():
        assert shared.sha(ROOT/f) == digest, f
    out.mkdir(exist_ok=False)
    shared.save(out/"protocol.json", p)
    build(out, p)
    cases = read(ROOT/p["packets"])
    assert len(cases) == len({c["game"] for c in cases}) == 54
    allocation = shared.hardware(p["resources"], p["resources"]["maximumWorkers"])
    shared.save(out/"allocation.json", allocation)
    shared.bounded.LANES = allocation["lanes"]

    def one(c, lane):
        d = out/"decisions"/c["game"]
        d.mkdir(parents=True)
        shared.save(d/"private.json", c)
        run = shared.bounded.run_logged([sys.executable, "-Bu", __file__, path, d], d/"worker", lane, timeout=360)
        if run["returncode"]:
            raise RuntimeError((d/"worker/stderr.txt").read_text()[-1200:])
        return dict(ok=True, id=c["game"], hash=shared.sha(d/"sealed.json"))

    def receipt(row):
        with (out/"receipts.jsonl").open("a") as f:
            print(json.dumps(row), file=f)
    done = shared.schedule(cases, allocation["lanes"], one, receipt)
    assert len(done)==54 and all(r["ok"] for r in done)
    shared.save(out/"sealed.json", dict(cases=len(done), receipts=shared.sha(out/"receipts.jsonl")))


if __name__ == "__main__":
    main(Path(sys.argv[1]).resolve())
