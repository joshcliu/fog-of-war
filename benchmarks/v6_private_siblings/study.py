"""Test a witnessed side line inside the submitted solver on registered private turns."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.v5_deadline_reserve.player import wire
from benchmarks.v6_live_forks.build import BASE
from benchmarks.v6_private_siblings.build import build


PANEL = ROOT / "results/sketch5-v6-belief-parallel-playing-2026-11-21-v1"
ENGINE = ROOT / "reference/assets/stockfish14"
ORIGINAL = ROOT / "results/local-v6-paired-preference-playing-2026-11-21-v2/original"
HERE = Path(__file__).resolve().parent


def save(path, value):
    with path.open("x") as stream:
        json.dump(value, stream, indent=2)
        stream.write("\n")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def enroll():
    roster = [s for s in json.loads((PANEL / "match-fixtures.json").read_bytes()) if s["arm"] == "one"]
    slots = []
    for i, seed in enumerate(sorted({s["seed"] for s in roster})[:16]):
        side = "black" if i % 2 else "white"
        spec, = [s for s in roster if s["seed"] == seed and s["color"] != side]
        folder = PANEL / "match" / spec["id"]
        cmd = json.loads((folder / "receipt.json").read_bytes())["commands"][int(side == "black")]
        assert cmd[cmd.index("--brain")+1].endswith("sketch5-v5-hard-deadline-reserve-2026-11-19-v1/brain")
        trace = list(map(json.loads, gzip.decompress((folder / (side + ".jsonl.gz")).read_bytes()).splitlines()))
        turns = [r["decision"] for prev,r in zip(trace, trace[1:]) if 4 <= r["decision"] <= 7
                 and r.get("freshWorlds",0) > 0 and r["decisionSource"] == prev["decisionSource"] == "search"
                 and max(prev["positions"],r["positions"]) <= 32768]
        slot = dict(id=spec["id"], side=side, nativeSeed=spec[side+"Seed"], turn=next(iter(turns),None),
                    trace=digest(folder / (side+".jsonl.gz")), replay=digest(folder / "replay.json.gz"))
        if slot["turn"]:
            frames = json.loads(gzip.decompress((folder / "replay.json.gz").read_bytes()))["frames"]
            ix = int(side == "black")
            packets = []
            for turn in range(1,slot["turn"]+1):
                ply = 2*(turn-1)+ix
                views = [frame[side] for frame in frames[max(0,ply-1):ply+1]]
                previous = "-" if turn == 1 else frames[ply-1]["move"]
                packets.append(dict(seq=turn,bank=frames[ply]["clocks"][ix],views=views,previous=previous))
            slot["packets"] = packets
        slots.append(slot)
    assert len(slots) == 16
    return slots


def verify_witness(row, packet, white):
    parent,actual,other,reply,factual,sibling = row
    assert actual != other and actual == packet["previous"] and factual != sibling
    suffixes = []
    for first, fen in ((actual,factual),(other,sibling)):
        board = referee.FowBoard(parent)
        assert board.turn == white
        views, menus, mine = [], [], []
        for uci in (first,reply):
            assert board.halfmove_clock < 8 and referee.outcome(board, Counter()) is None
            moves = referee.fow_moves(board)
            assert board.parse_uci(uci) in moves
            board.push(board.parse_uci(uci))
            views.append(referee.observation(board, not white))
            mine.append(referee.observation(board, white))
            if len(views)==1: menus = sorted(m.uci() for m in referee.fow_moves(board))
        assert board.fen(en_passant="fen", promoted=True) == fen
        assert board.halfmove_clock < 8 and referee.outcome(board, Counter()) is None
        if first == actual: assert mine == packet["views"]
        suffixes.append((views, menus))
    assert suffixes[0] == suffixes[1]


def play(binary, mode, case):
    env = {k:v for k,v in os.environ.items() if not k.startswith("FOW_")}
    if mode:
        env.update(FOW_OPPONENT_SIBLINGS=mode, FOW_SIBLING_FIRST=str(case["turn"]), FOW_SIBLING_AUDIT="1")
    end = time.monotonic()+480
    packets = b"".join(wire(p["seq"],p["previous"],"-",p["bank"],end,p["views"]) for p in case["packets"])
    run = subprocess.run([binary, "candidate", case["side"][0], str(case["nativeSeed"]), ENGINE, "32"],
                         input=packets,stdout=subprocess.PIPE,stderr=subprocess.PIPE,env=env,timeout=500)
    if run.returncode: raise RuntimeError(run.stderr.decode()[-2000:])
    first,*lines = run.stdout.splitlines()
    assert first==b"READY" and len(lines)==case["turn"]
    return [json.loads(line) for line in lines]


def signature(row):
    return [row[k] for k in ("seq","choice","strategy","positions","rootWorlds","carriedWorlds",
                             "freshWorlds","iterations","expansions","infosets")]


def case_run(case, binary, dest):
    if not case["turn"]: return dict(id=case["id"],absent=True)
    # Compare both controls on identical private inputs before replacing any memory.
    baseline = play(ORIGINAL,None,case)
    disabled = play(binary,None,case)
    assert list(map(signature,baseline)) == list(map(signature,disabled))
    arms = {}
    for mode in ("shared","separate"):
        rows = play(binary,mode,case)
        assert list(map(signature,rows[:-1])) == list(map(signature,baseline[:-1]))
        row = rows[-1]
        assert row["positions"] == baseline[-1]["positions"] and row["rootWorlds"] == baseline[-1]["rootWorlds"]
        assert row["freshWorlds"] == baseline[-1]["freshWorlds"]
        for witness in row["siblingWitnesses"]:
            verify_witness(witness,case["packets"][-1],case["side"]=="white")
        assert row["siblingPairs"] == len(row["siblingWitnesses"]) <= 8 and not row["siblingCutoff"]
        arms[mode]=row
    a,b = arms["shared"],arms["separate"]
    assert a["siblingWitnesses"] == b["siblingWitnesses"] and b["siblingCoupledPairs"] == 0
    if not a["siblingPairs"]: assert signature(a) == signature(b) == signature(baseline[-1])
    result = dict(id=case["id"],turn=case["turn"],side=case["side"],parityTurns=len(baseline),
                  baseline=baseline[-1],arms=arms)
    save(dest / (case["id"]+".json"), result)
    return result


def main(dest):
    dest.mkdir(exist_ok=False)
    roster = enroll()
    save(dest / "roster.json",roster)
    source = {str(p.relative_to(ROOT)):digest(p) for p in [*sorted(BASE.iterdir()),HERE/"build.py",
              HERE/"siblings.hpp",HERE/"design.md",HERE/"study.py",ENGINE,ORIGINAL,Path(referee.__file__)] if p.is_file()}
    save(dest / "inputs.json",source)
    binary=build(dest)
    with ThreadPoolExecutor(max_workers=4) as workers:
        rows=list(workers.map(lambda c: case_run(c,binary,dest),roster))
    complete=[r for r in rows if not r.get("absent")]
    shared=[r["arms"]["shared"] for r in complete]
    covered=sum(r["siblingPairs"]>0 for r in shared)
    coupled=sum(r["siblingCoupledPairs"]>0 for r in shared)
    changed=sum(r["arms"]["shared"]["choice"]!=r["arms"]["separate"]["choice"] for r in complete)
    summary=dict(enrolled=len(complete),slots=len(roster),verifiedWitnesses=sum(r["siblingPairs"] for r in shared),
                 originsWithWitnesses=covered,originsWithCoupledReply=coupled,sharedVsSeparateMoveChanges=changed,
                 sharedVsNativeMoveChanges=sum(r["arms"]["shared"]["choice"]!=r["baseline"]["choice"] for r in complete),
                 fixedWorkParityTurns=sum(r["parityTurns"] for r in complete),terminalGames=0,
                 qualifiesForTerminalPilot=covered>=8 and coupled>=4 and changed>=2,binary=digest(binary),
                 roster=digest(dest/"roster.json"),sourceManifest=digest(dest/"inputs.json"))
    save(dest/"summary.json",summary)
    print(json.dumps(summary))


if __name__=="__main__":
    with compute_slot("Native V6 search with witnessed hidden alternative histories"):
        main(Path(sys.argv[1]).resolve())
