"""Measure how far an immutable opening tree follows later live private histories."""
from collections import defaultdict
import gzip
import hashlib
import json
from pathlib import Path
from statistics import median
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.v6_opening_search_memory.private_history_coverage import TEST, FROZEN
from benchmarks.overflow_fork.family import referee


def read(path):
    return json.loads(path.read_bytes())


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def private_events(frames):
    events = []
    for ply, frame in enumerate(frames[:-1]):
        events.append("o:" + frame["white"])
        if ply % 2 == 0:
            yield ply // 2 + 1, " ".join(events)
            events.append("a:" + frames[ply + 1]["move"])


def archives(cohorts=TEST):
    for cohort in cohorts:
        folder = ROOT / f"results/sketch5-v6-{cohort}-2026-11-21-v1/match"
        files = sorted(folder.glob("control-*/spec.json"))
        assert len(files) == 50
        for spec in files:
            if read(spec)["color"] != "black":
                continue
            command = read(spec.parent/"receipt.json")["commands"][0]
            assert command[command.index("--brain")+1].endswith(FROZEN)
            yield cohort + "/" + spec.parent.name, "archive", spec.parent/"replay.json.gz"


def analyze(study, executable, panel, games, refine_view=None):
    pages = [line.split() for line in (study/"lookup.txt").read_text().splitlines()]
    by_key = {(move, own, view): file for move, own, view, file in pages}
    inputs = defaultdict(list)
    records = defaultdict(list)
    counts = defaultdict(int)
    for game_id, arm, path in games:
        counts[arm] += 1
        with gzip.open(path, "rt") as stream:
            frames = json.load(stream)["frames"]
        if len(frames) <= 3:
            continue
        file = by_key.get((frames[1]["move"], frames[1]["white"], frames[2]["white"]))
        if file is None:
            continue
        for turn, key in private_events(frames):
            if turn > 12:
                break
            if turn >= 2:
                inputs[file].append((game_id, arm, turn, key))
    initial = referee.observation(referee.FowBoard(), True)
    for move, own, view, file in pages:
        queries = inputs[file]
        start = f"o:{initial} a:{move} o:{own} o:{view}"
        keys = list(dict.fromkeys([start, *(key for _, _, _, key in queries)]))
        assert all(key == start or key.startswith(start + " ") for key in keys)
        command = [executable, study/file, move, own, view]
        queries_text = "\n".join(keys)+"\n"
        if refine_view:
            lines = refine_view(command, queries_text)
        else:
            answer = subprocess.run(command,input=queries_text,text=True,capture_output=True,check=True)
            lines = answer.stdout.splitlines()
        table = {k: tuple(map(int, line.split())) for k,line in zip(keys, lines, strict=True)}
        expected = panel[view]
        assert table[start][0] == expected["actualRoots"]
        if not refine_view:
            assert table[start][2] == expected["actualExpanded"]
        for game_id, arm, turn, key in queries:
            paths, expanded, subtree = table[key]
            assert 0 <= expanded <= paths and expanded <= subtree
            rows = records[game_id, arm]
            if rows and not rows[-1]["subtree"]:
                assert not paths
            rows.append(dict(turn=turn, paths=paths, expanded=expanded, subtree=subtree))
    phases = defaultdict(lambda: defaultdict(list))
    for (_, arm), series in records.items():
        for row in series:
            phases[arm][row["turn"]].append(row)
    summary = {}
    for arm, turns in phases.items():
        summary[arm] = {turn: dict(eligible=len(rows), withExpanded=sum(r["subtree"]>0 for r in rows),
                                    present=sum(r["paths"]>0 for r in rows),
                                    medianExpanded=median(r["subtree"] for r in rows))
                        for turn, rows in sorted(turns.items())}
    return dict(totalGames=dict(counts), byTurn=summary, pages={r[3]:digest(study/r[3]) for r in pages},
                games=[dict(game=g, arm=arm, trace=series) for (g, arm), series in sorted(records.items())])


def run(study, output, mode):
    source = Path(__file__).with_suffix(".cpp")
    output.mkdir(exist_ok=False)
    exe = (output/"lineage").resolve()
    subprocess.run(["c++","-O3","-std=c++17","-pthread","-I",study/"sources",source,"-o",exe],check=True)
    protocol = read(study/"protocol.json")
    previous = read(Path(protocol["textWorker"])/"protocol.json")
    panel = {r["view"]:r for line in (Path(previous["parent"])/"panel.jsonl").read_text().splitlines()
             if (r:=json.loads(line))["kind"]=="reply"}
    if mode == "archive":
        games = archives()
    elif mode == "match":
        assert read(study/"result.json")["pairs"] == 50
        games = [(str(protocol["firstSeed"]+i), arm, study/"forks"/str(protocol["firstSeed"]+i)/(arm+".json.gz"))
                 for i in range(50) for arm in ("ordinary","prepared")]
    else:
        raise ValueError(mode)
    result = analyze(study, exe, panel, games)
    result.update(source=digest(source), reader=digest(study/"sources/packed_page.hpp"),
                  probe=digest(exe), gameSet=mode)
    (output/"result.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result["byTurn"]))


if __name__ == "__main__":
    run(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3])
