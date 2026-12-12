"""Exercise actual-move feedback in two independent native workers with the course referee."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from contextlib import ExitStack
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.v5_deadline_reserve.player import Worker, wire
from benchmarks.v6_live_forks.build import BASE
from benchmarks.v6_live_forks.controller import replace
from benchmarks.v6_provisional_search import bookmark_study
from benchmarks.v6_provisional_search.handoff import Handoff, Turn

HERE = Path(__file__).resolve().parent


def build(out):
    src = out / "sources"
    shutil.copytree(BASE, src)
    bookmark_study.stage_source(src)
    shutil.copyfile(HERE / "native_handoff.hpp", src / "native_handoff.hpp")
    preview = src / "preview.hpp"
    preview.write_text(replace(preview.read_text(), "    Shadow(bool side,",
                               """    const Recall& read_recall() const { return recall; }
    Hist tip() const { return history; }
    Shadow(bool side,"""))
    cpp = src / "brain.cpp"
    body = replace(cpp.read_text(), '#include "belief.cpp"\n#include "adaptive.hpp"',
                   '#include "preview.hpp"\n#include "native_handoff.hpp"')
    body = replace(body, "        Options opt;", """        if (role=="helper") return run_handoff_helper(side,std::stoull(argv[3]),argv[4]);
        Options opt;""")
    body = replace(body, '            m.set("seq",seq);', """            if (bot) m.fields["consumed"]=consumed_events(bot->recall,bot->history);
            else {
                std::string menu="[";
                for (const auto& item:fallback.scores()) {
                    if(menu.size()>1) menu+=",";
                    menu+=quote(uci(item.first));
                }
                m.fields["menu"]=menu+"]";
            }
            m.set("seq",seq);""")
    cpp.write_text(body)
    subprocess.run(["c++", "-O3", "-std=c++17", "-pthread", cpp, "-o", out/"brain"], check=True)


def signature(side, events):
    digest = hashlib.sha256()
    for event in [side, *events]:
        encoded = event.encode("ascii")
        digest.update(len(encoded).to_bytes(4, "big"))
        digest.update(encoded)
    return digest.hexdigest()


def exercise(binary, side):
    color = "w" if side else "b"
    options = SimpleNamespace(brain=binary, seed=2193610000+int(side),
                              engine=ROOT/"reference/assets/stockfish14", rounds=4)
    board = referee.FowBoard()
    private_views = []
    transcript = []
    previous = "-"
    rows = []
    old_offer = None
    script = (["d7d5", "g8f6", "e7e6", "f8e7"] if side else
              ["d2d4", "g1f3", "e2e3", "f1e2"])
    with ExitStack() as stack:
        workers = {}
        for role in ["candidate", "helper", "standby"]:
            worker = Worker(options, role, color)
            stack.callback(worker.close)
            workers[role] = worker
        while len(rows) < 4:
            view = referee.observation(board, side)
            private_views.append(view)
            if board.turn != side:
                alternatives = sorted(move.uci() for move in referee.fow_moves(board))
                opp = next((move for move in script if move in alternatives), alternatives[0])
                board.push(board.parse_uci(opp))
                continue
            turn = len(rows) + 1
            if previous != "-":
                transcript.append("a:" + previous)
            transcript.extend("o:" + obs for obs in private_views)
            end = time.monotonic() + 25
            packet = wire(turn, previous, "-", 25., end, private_views)
            for worker in workers.values():
                worker.send(packet)
            receipts = {role: worker.read(end) for role, worker in workers.items()}
            if any(r is None or r["seq"] != turn for r in receipts.values()):
                raise RuntimeError("a native worker missed its engineering allowance")
            main, helper, standby = (receipts[name] for name in ("candidate", "helper", "standby"))
            current = Turn(turn, signature(color, transcript))
            arbiter = Handoff(current, 10., standby["menu"], standby["choice"])
            for receipt in (main, helper):
                if receipt["consumed"] != transcript:
                    raise ValueError("native private history diverged")
            if old_offer:
                assert not arbiter.receive(*old_offer, 6.)
            if turn > 1:
                helper_key = Turn(turn, signature(color, helper["consumed"]))
                assert helper["searchedRoots"] and arbiter.receive(helper_key, "provisional", helper["choice"], 7.)
            main_key = Turn(turn, signature(color, main["consumed"]))
            on_time = turn in (1, 4)
            assert arbiter.receive(main_key, "full", main["choice"], 8. if on_time else 10.) == on_time
            chosen = arbiter.tick(10.)
            assert chosen.source == ("full" if on_time else "provisional")
            assert main["positions"] > 0
            # Only the independent grader sees the actual legal moves.
            move = board.parse_uci(chosen.move)
            assert move in referee.fow_moves(board)
            rows.append(dict(turn=turn, previous=previous, chosen=chosen.move, source=chosen.source,
                             main=main["choice"], helper=helper["choice"], helperRoots=helper["searchedRoots"],
                             mainBoards=main["positions"], consumedEvents=len(transcript),
                             transcriptHash=current.history_digest))
            board.push(move)
            old_offer = (main_key, "full", main["choice"])
            previous = chosen.move
            private_views = []
    return rows


def run(dest):
    dest.mkdir(exist_ok=False)
    build(dest)
    os.environ["FOW_BOOKMARK"] = "1"
    rows = {name: exercise(dest/"brain", side) for name, side in (("white", True), ("black", False))}
    record = dict(seats=rows, controlledDeadlines=True, fullGames=0,
                  sourceHashes={str(p.relative_to(ROOT)):hashlib.sha256(p.read_bytes()).hexdigest()
                                for p in [Path(__file__).resolve(), HERE/"native_handoff.hpp", HERE/"native_handoff.md",
                                          HERE/"handoff.py", HERE/"bookmark_study.py", HERE/"bookmark.inc", HERE/"preview.hpp",
                                          BASE/"brain.cpp", ROOT/"vendor/mit-starter/referee.py"]},
                  binarySha256=hashlib.sha256((dest/"brain").read_bytes()).hexdigest())
    (dest/"summary.json").write_text(json.dumps(record,indent=2)+"\n")
    print(json.dumps(rows))


if __name__ == "__main__":
    with compute_slot("Two-core native private feedback qualification"):
        run(Path(sys.argv[1]).resolve())
