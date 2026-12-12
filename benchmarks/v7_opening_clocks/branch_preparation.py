"""Build an opt-in v7 and measure the exact prepared roots its next search uses."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
import gzip
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from unittest.mock import patch
from zipfile import ZipFile

from benchmarks.v7_opening_clocks import prepared_reply_study as base
from benchmarks.v7_opening_clocks.phase_profile import clocks
import referee

HERE = Path(__file__).resolve().parent
DESIGN = HERE / "branch_preparation_protocol.json"
PLAN = base.read(DESIGN)
OUT = base.ROOT / "results" / PLAN["id"]


def build():
    selection = base.read(base.ROOT / "submission/selected/current.json")
    archive = base.ROOT / selection["archive"]
    assert selection["arenaVersion"] == 7 and base.hash_file(archive) == selection["sha256"] == PLAN["release"]
    baseline = base.OUT
    pins = base.read(baseline / "build.json")
    assert pins["archive"] == PLAN["release"] and pins["pristine"] == base.hash_file(baseline / "pristine")
    assert pins["stockfish"] == base.hash_file(base.ENGINE)
    shutil.copy2(baseline / "pristine", OUT / "pristine")
    src = OUT / "sources"
    src.mkdir()
    with ZipFile(archive) as z:
        assert z.read("player.py") == Path(base.player.__file__).read_bytes()
        for name in z.namelist():
            if name.startswith("native/") and not name.endswith("/"):
                (src / Path(name).name).write_bytes(z.read(name))
            elif name.startswith("benchmarks/") and name.endswith(".py"):
                dest = OUT / "inference" / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(z.read(name))
        for name in ("0.npz", "1.npz"):
            assert z.read("model/" + name) == (base.MODEL / name).read_bytes()
    include = HERE / "branch_preparation.inc"
    shutil.copy2(include, src / include.name)
    search = src / "search.hpp"
    s = base.replace(search.read_text(), '    void construct(const Pool& belief,Hist history)',
                     '#include "branch_preparation.inc"\n    void construct(const Pool& belief,Hist history)')
    s = base.replace(s, '        phase="sample";', '        if(prepare_enabled)measure_prepared(next,history);\n        phase="sample";')
    search.write_text(s)
    brain = src / "brain.cpp"
    s = base.replace(brain.read_text(), '        Fallback fallback', '''        const char* config=std::getenv("FOGITOS_BRANCH_PREPARATION");
        const std::string setting=config?config:"off";
        if(setting!="off" && setting!="on")throw std::runtime_error("unknown branch preparation setting");
        Fallback fallback''')
    s = base.replace(s, '                        auto result=bot->search->solve', '''                        bot->search->prepare_enabled=setting=="on" && !prefix && !rounds;
                        auto result=bot->search->solve''')
    anchor = '                        choice=uci(result.first);m=std::move(result.second);'
    s = base.replace(s, anchor, anchor + '''
                        auto& tree=*bot->search;
                        if(tree.prepare_enabled){
                            m.set("preparedFrom",tree.matched_seq);
                            m.set("preparedUsed",tree.matched_prepared);
                            m.set("preparedUsedSeconds",tree.matched_seconds);
                            m.set("preparedExistingHere",tree.matched_existing);
                            if(seq>=2 && seq<=8 && seq%2==0 && bank>=90. && deadline-now()>=2.){
                                tree.prepared_seq=seq;
                                tree.prepare_branches(bot->history,result.first,m,deadline);
                            }
                        }''')
    brain.write_text(s)
    subprocess.run(["c++", "-O3", "-std=c++17", "-pthread", str(brain), "-o", str(OUT / "probe")], check=True)
    base.save(OUT / "build.json", dict(archive=PLAN["release"], pristine=pins["pristine"], model=pins["models"],
        stockfish=pins["stockfish"], binary=base.hash_file(OUT / "probe"), protocol=base.hash_file(DESIGN),
        runner=base.hash_file(Path(__file__)), referee=base.hash_file(Path(referee.__file__)),
        sources={p.name:base.hash_file(p) for p in src.iterdir()}))


def bot(name, seed, log):
    if name in ("capture", "uniform"):
        script = "baseline.py" if name == "capture" else "uniform_random.py"
        return [sys.executable, str(base.ROOT / "vendor/mit-starter" / script), "--seed", str(seed)]
    active = name == "prepared"
    return ["env", "FOGITOS_BRANCH_PREPARATION=" + ("on" if active else "off"), sys.executable,
            str(Path(base.player.__file__)), "--brain", str(OUT / ("probe" if active else "pristine")),
            "--role", "candidate", "--engine", str(base.ENGINE), "--seed", str(seed), "--metrics", str(log)]


def run_game(spec):
    seed, side, opponent = spec
    gid = f"{opponent}-{seed}-{side}"
    dest = OUT / "games" / gid
    dest.mkdir(parents=True)
    commands = [bot("prepared", seed, dest / "prepared.jsonl"), bot(opponent, seed+1000000, dest / "opponent.jsonl")]
    names = ["prepared", opponent]
    if side == "black":
        commands.reverse()
        names.reverse()
    base.save(dest / "commands.json", commands)
    replay = referee.run_match(*commands, base=180, increment=2, max_plies=20, match_id=gid,
                               white_name=names[0], black_name=names[1])
    with gzip.open(dest / "replay.json.gz", "xt") as f:
        json.dump(replay, f)
    board = referee.FowBoard()
    reps = Counter({referee.position_key(board): 1})
    for i, frame in enumerate(replay["frames"]):
        if i:
            assert not referee.outcome(board, reps)
            action = board.parse_uci(frame["move"])
            assert action in referee.fow_moves(board)
            board.push(action)
            reps[referee.position_key(board)] += 1
        assert frame == referee.make_frame(board, frame["clocks"], frame["move"])
    if not replay.get("failedSide"):
        assert (referee.outcome(board, reps) or ("1/2-1/2", "Move limit reached")) == (replay["result"], replay["reason"])
        assert referee.outcome(board, reps) or len(replay["frames"]) == 21
    turns = clocks(replay, side)
    clocks(replay, "white" if side == "black" else "black")
    records = dest / "prepared.jsonl"
    logs = [json.loads(line) for line in records.read_text().splitlines()] if records.exists() else []
    assert abs(len(turns)-len(logs)) <= 1
    grants = {}
    for i, (turn, row) in enumerate(zip(turns, logs), 1):
        assert row["move"] == turn["move"] and abs(row["bank"] - turn["bank"]) < .0001
        origin = row.get("preparedFrom", 0)
        if origin:
            assert origin in grants and origin < i
            hits = row["preparedUsed"]
            seconds = row["preparedUsedSeconds"]
            assert 0 <= hits <= grants[origin]["expanded"]
            assert 0 <= seconds <= grants[origin]["seconds"] + 1e-5
            assert not hits or (origin == i-1 and row["decisionSource"] == "search")
            grants[origin].update(used=hits, usedSeconds=seconds, nextSource=row["decisionSource"])
        if "preparedAction" in row:
            assert i in (2, 4, 6, 8) and row["move"] == row["preparedAction"]
            assert turn["bank"] >= 90 and 0 <= row["preparedSeconds"] <= turn["elapsed"]+.001
            grants[i] = dict(turn=i, move=row["move"], seconds=row["preparedSeconds"], expanded=row["preparedNew"],
                              parentExpansions=row["preparedOppExpanded"], preexisting=row["preparedExisting"],
                              used=0, usedSeconds=0., nextSource=None)
    result = dict(id=gid, side=side, opponent=opponent, failedSide=replay.get("failedSide"),
                  reason=replay["reason"], missingFinal=len(turns)-len(logs), grants=list(grants.values()))
    base.save(dest / "audit.json", result)
    print(gid, len(grants), sum(g["used"] for g in grants.values()), flush=True)
    return result


def main():
    OUT.mkdir(exist_ok=False)
    shutil.copyfile(DESIGN, OUT / "protocol.json")
    build()
    os.environ.update(FOW_TACTICAL32="tactical", FOW_STREAMED_SEARCH="0", FOW_PRIOR_MODEL=str(base.MODEL),
                      FOW_PRIOR_SCRIPT=str(OUT / "inference/benchmarks/v6_tactical_sampler/server.py"),
                      FOW_PRIOR_PYTHON=sys.executable, FOGITOS_BRANCH_PREPARATION="off",
                      OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", MKL_NUM_THREADS="1")
    with patch.object(base, "OUT", OUT):
        base.parity()
    roster = [(s, c, o) for s in PLAN["seeds"] for c in base.SIDE for o in ("v7", "uniform", "capture")]
    roster.sort(key=lambda r:sha256(repr(r).encode()).hexdigest())
    base.save(OUT / "roster.json", roster)
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(run_game, roster))
    grants = [g for r in results for g in r["grants"]]
    hits = [r for r in results if any(g["used"] for g in r["grants"])]
    spent = sum(g["seconds"] for g in grants)
    earned = sum(g["usedSeconds"] for g in grants)
    hit_turns = sum(g["used"] > 0 for g in grants)
    styles = sorted({r["opponent"] for r in hits})
    forfeits = sum(bool(r["failedSide"]) for r in results)
    report = dict(games=len(results), grants=len(grants), hits=hit_turns, gamesWithHits=len(hits), stylesWithHits=styles,
                  expanded=sum(g["expanded"] for g in grants), used=sum(g["used"] for g in grants),
                  spent=spent, usedSeconds=earned, fraction=earned/spent if spent else 0, forfeits=forfeits,
                  advance=bool(spent and hit_turns>=12 and len(hits)>=6 and len(styles)==3 and earned/spent>=.20 and not forfeits))
    base.save(OUT / "result.json", report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    with base.compute_slot(PLAN["id"]):
        main()
