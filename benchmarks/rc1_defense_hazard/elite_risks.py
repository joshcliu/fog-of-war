"""Diagnose a completed matched panel using every compatible board before each choice."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.paper_clock.study import sha, save


def main(out):
    report = json.loads((out/"report.json").read_text())
    src = ROOT/"results/sketch5-obscuro-transfer-2026-11-18-v1/source/native"
    rows = []
    with tempfile.TemporaryDirectory() as tmp:
        probe = Path(tmp)/"probe"
        subprocess.run(["c++", "-O3", "-std=c++17", "-pthread", src/"obscuro.cpp", "-o", probe], check=True)
        for case in report["rows"]:
            if "censored" in case:
                continue
            frames = json.loads((ROOT/case["path"]).read_text())["frames"]
            side, ply = case["side"], case["ply"]
            seat = int(side == "black")
            instructions = [side]
            for i in range(ply+1):
                instructions.append("observe " + frames[i][side])
                if i % 2 == seat:
                    instructions.append("update " + str(frames[i]["clocks"][seat]))
                    if i < ply:
                        instructions.append("move " + frames[i+1]["move"])
            instructions.append("risks")
            cmd = [probe, "--mode", "reference", "--paper-v2", "--capacity", "4000000", "--overflow-sample",
                   "262144", "--worlds", "256", "--seconds", "1", "--seed", str(case["seed"]), "--probe", "transfer-replay"]
            proc = subprocess.run(cmd, input="\n".join(instructions)+"\n", text=True, capture_output=True, check=True)
            *updates, risks = map(json.loads, proc.stdout.splitlines())
            trace = json.loads((out/(case["id"]+".prediction.json")).read_text())["trace"]
            assert len(trace) == len(updates)
            assert all(u["overflow"] == 0 and u["positions"] == r["positions"] for u, r in zip(updates, trace))
            n = trace[-1]["positions"]
            assert len(risks) == case["menuSize"] and all(0 <= v <= n for v in risks.values())
            rows.append(dict(id=case["id"], positions=n, risks=risks, rc1Risk=risks[case["rc1Move"]],
                             historicalRisk=risks[case["historicalMove"]], minimum=min(risks.values())))
    path = out/"private-risks.json"
    if path.exists():
        raise FileExistsError(path)
    save(path, dict(cases=rows, input=sha(out/"report.json"), script=sha(Path(__file__)),
                    sources={f.name:sha(f) for f in src.iterdir() if f.is_file()}))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
