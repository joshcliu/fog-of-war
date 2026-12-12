"""Seal private defender inputs for both counterfactual continuations of each reached view."""
from collections import Counter
from datetime import datetime, timezone
from itertools import islice
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from referee import fow_moves, observation, outcome, position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.strategic_options.refutation_study import Defender, OUT as WITNESS
from benchmarks.strategic_options.register_follow_through import FORECAST, PLAN, lookup
from benchmarks.strategic_options.survey import model_paths
from benchmarks.strategic_options.verify import reply_edges
from benchmarks.submission_composition.study import read, save, sha

HERE = Path(__file__).resolve().parent
DESIGN = HERE/"defender-policy-queries.json"
LOCAL = ROOT/"results/local-defender-policy-queries-2026-11-17-v1"
SEED = 851177000


def referee_case(parent, origin, events, line, known_views):
    board, counts, clocks, histories = position(parent, origin)
    defender = "black" if origin["side"] == "white" else "white"
    history = histories[defender]
    for offset, (move, event) in enumerate(zip(line, events, strict=True)):
        color = int(not board.turn)
        assert move in {m.uci() for m in fow_moves(board)} and 0 <= event["elapsed"] < clocks[color]
        if offset == 1:
            assert ("white", "black")[color] == defender
            history["ownMoves"][str(origin["ply"] + offset)] = move
        board.push_uci(move)
        clocks[color] += 2 - event["elapsed"]
        assert clocks == event["clocks"]
        history["observations"].append(observation(board, defender == "white"))
        if offset < 2:
            assert observation(board, origin["side"] == "white") == known_views[offset]
        counts[position_key(board)] += 1
        if outcome(board, counts) is not None:
            assert offset == 2
            return None
    assert board.turn == (defender == "white")
    return board, defender, clocks[int(defender == "black")], {k:history[k] for k in ("observations", "ownMoves")}


def register():
    design, parent = read(DESIGN), read(PLAN)
    archive = ROOT/parent["output"]
    assert (archive/"challenger-review.json").exists() and not (archive/"failure.json").exists()
    tables = read(FORECAST/"policies.json")
    assert sha(FORECAST/"policies.json") == read(FORECAST/"protocol.json")["policyHash"]
    reasons, stems = Counter(), {}
    remote = {k:v for k,v in parent["remoteHashes"].items() if k.endswith(("manifest.json", "fogitos-v5.zip"))}
    for j in sorted(parent["jobs"], key=lambda j:j["index"]):
        if j["action"] != 1:
            continue
        c = parent["cases"][str(j["parent"])]
        path = archive/f"branch-{j['index']:04d}"
        reason, rec = lookup(path, c, tables[str(j["parent"])]["full"][c["actions"][1]])
        reasons[reason] += 1
        if rec is None:
            continue
        with (path/"moves.jsonl").open() as stream:
            events = list(map(json.loads, islice(stream, 3)))
        first, reply, original = [e["move"] for e in events]
        assert first == c["actions"][1] and original == rec["actions"][0]
        stem = stems.setdefault((c["index"], first, reply), dict(events=events, views=rec["views"], pairs={}))
        assert rec["views"] == stem["views"]
        stem["pairs"].setdefault(tuple(rec["actions"]), j["index"])
        for f in (path/"moves.jsonl", path/c["side"]/"private-rpc.jsonl", ROOT/parent["discovery"]/c["id"]/"prefix.json"):
            remote[str(f.relative_to(ROOT))] = sha(f)
    odds, head = map(read, model_paths())
    witness = Defender(WITNESS/"refutation.so")
    queries, matches, terminals, jobs = [], [], [], []
    for si, ((oi, first, reply), stem) in enumerate(stems.items()):
        c = parent["cases"][str(oi)]
        ids = {}
        for third in dict.fromkeys(a for pair in stem["pairs"] for a in pair):
            line = [first, reply, third]
            state = referee_case(parent, c, stem["events"], line, stem["views"])
            if state is None:
                terminals.append(dict(origin=oi, moves=line))
                ids[third] = None
                continue
            board, defender, clock, private = state
            distribution = {m.uci():w for m,w in reply_edges(board, odds, head["weights"])}
            scores = witness.witness(board)
            legal = sorted(m.uci() for m in fow_moves(board))
            assert set(scores) == set(legal) and set(distribution) <= set(legal)
            assert abs(sum(distribution.values()) - 1) < 1e-8
            i = ids[third] = len(queries)
            queries.append(dict(origin=oi, moves=line, ply=c["ply"]+3, side=defender, clock=clock, private=private,
                legal=legal, behavior=distribution, witness=sorted(m for m,v in scores.items() if v==max(scores.values()) and v>=3)))
            for bot in ("release","misty-resolve"):
                for r in range(2):
                    jobs.append(dict(index=len(jobs), case=i, bot=bot, repeat=r, seed=SEED+64*si+4*r))
        for (native, planned), source in stem["pairs"].items():
            matches.append(dict(origin=oi, first=first, reply=reply, archiveBranch=source, native=ids[native], planned=ids[planned]))
    assert len({(q["origin"], *q["moves"]) for q in queries}) == len(queries)
    seeds = {j["seed"] for j in jobs}
    for f in (ROOT/"benchmarks/plans").glob("*.json"):
        if str(SEED) in f.read_text():
            old = read(f)
            assert not any(isinstance(j,dict) and j.get("seed") in seeds for j in old.get("jobs",[]))
    files = [DESIGN, HERE/"defender_queries.py", Path(__file__), HERE/"register_follow_through.py"]
    supply = dict(selection=reasons, origins=len({q["origin"] for q in queries}), uniqueInputs=len(queries),
                  queries=len(jobs), terminals=terminals, matches=matches)
    provenance = {str(f.relative_to(ROOT)):sha(f) for f in [PLAN, FORECAST/"policies.json",
                  WITNESS/"refutation.so", WITNESS/"mechanics.json", *model_paths()]}
    LOCAL.mkdir(exist_ok=False)
    for name,data in (("supply",supply),("queries",queries),("provenance",provenance)):
        f=LOCAL/(name+".json")
        save(f,data)
        files.append(f)
    hashes = {k:v for k,v in parent["hashes"].items() if k.split("/")[0] in ("scripts","benchmarks","vendor","research")}
    hashes.update({str(f.relative_to(ROOT)):sha(f) for f in files})
    p = {k:parent[k] for k in ("python","payload","nativePython","resources","rosterPlan","branchWallSeconds","wallSeconds")}
    p.update(id=design["id"],output="results/"+design["id"],hashes=hashes,remoteHashes=remote,
             runner=str((HERE/"defender_queries.py").relative_to(ROOT)), queries=str((LOCAL/"queries.json").relative_to(ROOT)),
             design=str(DESIGN.relative_to(ROOT)), jobs=jobs, registeredAt=datetime.now(timezone.utc).isoformat())
    save(ROOT/"benchmarks/plans"/(design["id"]+".json"),p)
    print(dict(selection=reasons, origins=supply["origins"], queries=len(jobs), inputs=len(queries), terminals=len(terminals)))


if __name__ == "__main__":
    with compute_slot("seal private defender histories and counterfactual clocks"):
        register()
