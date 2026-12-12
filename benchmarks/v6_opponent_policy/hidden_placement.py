"""Seal opening predictions from private inputs, then audit them on the actual diagrams."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
import math
from pathlib import Path
import statistics
import subprocess
import sys

from benchmarks.overflow_fork.family import referee
from benchmarks.v6_opponent_policy.build import SHA
from benchmarks.v6_phase_clock.matrix import interval

ROOT = Path(__file__).resolve().parents[2]
FROZEN = "results/sketch5-v5-hard-deadline-reserve-2026-11-19-v1"
MODEL = ROOT / "results/local-v6-opponent-policy-support-2026-11-21-v1/table.json"
COHORTS = {
    "sampler": ("sketch5-v6-tactical-sampler-50-2026-11-21-v2", "current"),
    "prospective": ("sketch5-v6-opponent-policy-search-2026-11-21-v1", "control"),
}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_gz(path):
    with gzip.open(path, "rt") as f:
        return json.load(f)


def private_input(frames, side, end):
    own_seat = int(side == "black")
    return (side, tuple((frames[i+1]["move"] if i % 2 == own_seat else "-", frames[i+1][side])
                       for i in range(end)))


def reference(query, table):
    side_name, history = query
    side = side_name == "white"
    initial = referee.FowBoard()
    other = "black" if side else "white"
    paths = [(initial, (other, "o:"+referee.observation(initial, not side)), 1., 1.)]
    for actual, view in history:
        expanded = []
        for b, events, prior, modeled in paths:
            ours = b.turn == side
            assert ours == (actual != "-")
            legal = sorted(referee.fow_moves(b), key=lambda m:m.uci())
            entry = None if ours else table.get(events)
            if entry:
                assert entry["legal"] == [m.uci() for m in legal]
            for m in legal:
                if ours and m.uci() != actual:
                    continue
                child = b.copy(stack=False)
                child.push(m)
                if referee.observation(child, side) != view or referee.outcome(child, Counter()) is not None:
                    continue
                uniform = 1. if ours else 1./len(legal)
                chance = uniform if entry is None else (
                    .2*uniform + .8*entry["counts"].get(m.uci(), 0)/sum(entry["counts"].values()))
                additions = () if ours else ("a:"+m.uci(),)
                expanded.append((child, events + additions + ("o:"+referee.observation(child, not side),),
                                 prior*uniform, modeled*chance))
        paths = expanded
    result = defaultdict(lambda:[0., 0.])
    for board, _, p, q in paths:
        slot = result[board.board_fen()]
        slot[0] += p
        slot[1] += q
    return result


def encode(query):
    side, events = query
    return " ".join([side, str(len(events)), *(token for pair in events for token in pair)])


def materialize(out, cohort):
    job, arm = COHORTS[cohort]
    files = sorted((ROOT / "results" / job / "match").glob(arm+"-*/spec.json"))
    assert len(files) == 50
    assert sha(MODEL) == SHA
    table = {tuple(e["history"]):e for e in json.loads(MODEL.read_bytes())["entries"]}
    cases, queries, crosschecks = [], {}, {}
    for f in files:
        spec = json.loads(f.read_bytes())
        side = spec["color"]
        cmd = json.loads((f.parent/"receipt.json").read_bytes())["commands"][int(side == "white")]
        assert cmd[cmd.index("--brain")+1].endswith("/"+FROZEN+"/brain")
        frames = read_gz(f.parent/"replay.json.gz")["frames"]
        for turn in range(1, 4):
            end = (turn-1)*2 + int(side == "black")
            if len(frames) <= end+1:
                continue
            private = private_input(frames, side, end)
            q = queries.setdefault(private, len(queries))
            if turn == 3:
                crosschecks.setdefault(side, private)
            cases.append(dict(id=spec["id"], seed=spec["seed"], color=side, turn=turn,
                              ply=end, query=q, replay=str((f.parent/"replay.json.gz").relative_to(ROOT))))
    # The subprocess receives only each player's observations and that player's own moves.
    native_src = Path(__file__).with_name("hidden_lines.cpp")
    header = out / "frozen_policy.hpp"
    encoded = []
    for history, entry in table.items():
        tokens = [history[0], str(len(history)-1), *history[1:]]
        for move in entry["legal"]:
            tokens.extend([move, str(entry["counts"].get(move,0))])
        encoded.append(" ".join(tokens))
    header.write_text('static constexpr char opponent_table[] = R"FOW(\n'+'\n'.join(encoded)+'\n)FOW";\n')
    binary = out / "hidden-lines"
    subprocess.run(["c++","-O3","-std=c++17","-I"+str(ROOT/FROZEN/"sources"),"-I"+str(out),
                    str(native_src),"-o",str(binary)],check=True)
    data = subprocess.check_output([binary], input="".join(encode(k)+"\n" for k in queries), text=True)
    lines = iter(data.splitlines())
    predictions = []
    for key in queries:
        n = int(next(lines))
        mass = {}
        for _ in range(n):
            fen, uniform, model = next(lines).split()
            assert fen not in mass
            mass[fen] = [float(uniform), float(model)]
        assert n and all(min(v)>0 for v in mass.values())
        if key in crosschecks.values():
            expected = reference(key, table)
            assert mass.keys() == expected.keys()
            for fen, (p,q) in expected.items():
                assert math.isclose(mass[fen][0],p,rel_tol=1e-10) and math.isclose(mass[fen][1],q,rel_tol=1e-10)
        totals = list(map(sum,zip(*mass.values())))
        posterior = {fen:[p/totals[0],q/totals[1]] for fen,(p,q) in mass.items()}
        assert all(abs(sum(v[i] for v in posterior.values())-1)<1e-9 for i in (0,1))
        predictions.append(posterior)
    assert next(lines,None) is None and len(crosschecks) == 2
    with gzip.open(out/"predictions.json.gz","wt") as f:
        json.dump(dict(tableSha256=SHA, inputs=list(queries), predictions=predictions, cases=cases), f)
    return dict(scorer=sha(binary), independentlyChecked=[queries[v] for v in crosschecks.values()])


def grade(out):
    pin = sha(out/"predictions.json.gz")
    sealed = read_gz(out/"predictions.json.gz")
    graded = []
    for case in sealed["cases"]:
        paths = sealed["predictions"][case["query"]]
        frames = read_gz(ROOT/case["replay"])["frames"]
        board = referee.FowBoard()
        for frame in frames[1:case["ply"]+1]:
            board.push_uci(frame["move"])
        target = board.board_fen()
        p,q = paths[target]
        top = max(paths, key=lambda f:paths[f][1])
        graded.append(dict(**case, worlds=len(paths), actual=target, prediction=top,
                           prior=p, model=q, confidence=paths[top][1], correct=target==top))
    def metrics(rows):
        return dict(n=len(rows), gainVsUniformPlay=statistics.fmean(math.log(r["model"]/r["prior"]) for r in rows),
                    gainVsUniformBoards=statistics.fmean(math.log(r["model"]*r["worlds"]) for r in rows),
                    meanTrueMass=statistics.fmean(r["model"] for r in rows),
                    meanBaselineTrueMass=statistics.fmean(r["prior"] for r in rows))
    ambiguous = [r for r in graded if r["worlds"]>1]
    confident = [r for r in ambiguous if r["confidence"]>=.8]
    summary = metrics(ambiguous)
    games = len({r["id"] for r in confident})
    hits = sum(r["correct"] for r in confident)
    per_color = {s:metrics([r for r in ambiguous if r["color"]==s]) for s in ("white","black")}
    clusters = defaultdict(list)
    for r in ambiguous:
        clusters[r["seed"]].append(math.log(r["model"]/r["prior"]))
    gain = interval([statistics.mean(v) for v in clusters.values()])
    passed = (min(summary["gainVsUniformPlay"],summary["gainVsUniformBoards"])>=.5 and
              all(min(v["gainVsUniformPlay"],v["gainVsUniformBoards"])>0 for v in per_color.values()) and
              games>=15 and hits>=.8*len(confident))
    result = dict(sealedSha256=pin, positions=len(graded), ambiguous=summary, singleton=len(graded)-len(ambiguous),
                  byColor=per_color, confidentDecisions=len(confident), confidentGames=games, correct=hits,
                  equalSeedGain=gain, passed=passed)
    (out/"grades.json").write_text(json.dumps(graded,indent=2)+"\n")
    return result


if __name__=="__main__":
    cohort, name = sys.argv[1:]
    out = Path(name).resolve()
    out.mkdir(exist_ok=False)
    info = materialize(out, cohort)
    result = dict(**info, **grade(out))
    (out/"result.json").write_text(json.dumps(result,indent=2)+"\n")
    print(json.dumps(result), flush=True)
