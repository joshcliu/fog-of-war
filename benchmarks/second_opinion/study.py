"""Lock choices before reading held-out board outcomes or running counterfactual branches."""
import argparse
from pathlib import Path
import sys
import subprocess
ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compiled_reach.width_study import case_from
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.resources import hardware
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.submission_composition.study import read, save, sha, unpack
from referee import FowBoard, observation, fow_moves


def main(plan):
    with compute_slot(plan["id"]):
        out = ROOT / plan["output"]
        out.mkdir(exist_ok=False)
        save(out / "protocol.json", plan)
        def verify():
            for path, digest in plan["hashes"].items():
                assert sha(ROOT / path) == digest, path
        verify()
        unpack(ROOT / plan["archive"], out / "bot", plan["archiveSha256"])
        hw = hardware(plan["resources"], len(plan["cases"]))
        save(out / "hardware.json", hw)
        def play(index, lane):
            dest = out / f"case-{index:02}"
            dest.mkdir()
            private = case_from(plan, plan["cases"][index], dest)
            if private is None:
                return dict(ok=True, index=index, status="no eligible source")
            save(dest / "private.json", private)
            cmd = ["taskset", "-c", ",".join(map(str, hw["lanes"][lane])), str(ROOT / plan["python"]),
                   "-I", "-S", "-B", str(Path(__file__).with_name("actor.py")), str(out / "bot"),
                   str(dest / "private.json"), str(dest / "decision.json")]
            with (dest / "worker.log").open("x") as log:
                subprocess.run(cmd, stdout=log, stderr=log, check=True, timeout=310)
            row = read(dest / "decision.json")
            assert row["status"] in ("first only", "second attempted", "too few worlds"), row["status"]
            if "first" not in row:
                return dict(ok=True, index=index, status=row["status"])
            for snapshot in [row["first"]] + ([row["second"]] if "second" in row else []):
                for fen in set(snapshot["roots"]):
                    board = FowBoard(fen)
                    assert observation(board, board.turn) == private["observations"][-1]
                    assert {m.uci() for m in fow_moves(board)} == set(row["menu"])
            assert row["elapsed"] <= row["total"]
            assert not row["first"]["uci"]["restarts"] and not row["first"]["uci"]["hardKills"]
            if row["status"] == "second attempted":
                assert row["usable"]
            first = row["first"]["move"]
            other = row.get("second", {}).get("move", first)
            choice = row.get("decision", {"move": first})
            assert choice["move"] in (first, other)
            return dict(ok=True, index=index, status=row["status"], usable=row.get("usable", False),
                        different=first != other, switched=choice["move"] != first, decision=choice,
                        first=first, other=other, seconds=row["elapsed"], budget=row["total"])
        rows = schedule(list(range(len(plan["cases"]))), hw["lanes"], play,
                        lambda row: save(out / f"finish-{row.get('index', row.get('spec'))}.json",row))
        verify()
        usable = sum(bool(r.get("usable")) for r in rows)
        different = sum(bool(r.get("different")) for r in rows)
        switched = sum(bool(r.get("switched")) for r in rows)
        clean = len(rows) == len(plan["cases"]) and all(r["ok"] for r in rows)
        save(out / "gate.json", dict(passed=clean and different >= 8 and switched >= 4, clean=clean,
             usable=usable, different=different, switched=switched, cases=rows))

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--plan", required=True, type=Path)
    main(read(parser.parse_args().plan))
