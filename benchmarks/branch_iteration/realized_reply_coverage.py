"""Post-hoc coverage of the exact replies played against sealed first moves."""
from collections import Counter
from functools import lru_cache
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from referee import FowBoard, observation, outcome, position_key
from research.observation_planner import compatible_boards, legal
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.submission_composition.study import read, save, sha


@lru_cache(maxsize=8192)
def reply_signature(fen, move, response):
    b = FowBoard(fen)
    side = b.turn
    reps = Counter({position_key(b): 1})
    b.push_uci(move)
    reps[position_key(b)] += 1
    if outcome(b, reps) is not None or response not in legal(b):
        return None
    before = observation(b, side)
    b.push_uci(response)
    return before, observation(b, side)


def measure():
    name = "sketch5-population-planner-returns-2026-11-16-v1"
    p = read(ROOT / "benchmarks/plans" / (name + ".json"))
    folder = ROOT / p["output"]
    wire = read(folder / "wire-review.json")
    assert wire["privateBranches"] == len(p["jobs"])
    sealed = ROOT / "results/local-private-set-ranker-2026-11-16-v1-proposals"
    specs = {x["spec"]["id"]: x["spec"] for x in read(sealed / "cases.json")}
    roots = {}
    for key, c in p["cases"].items():
        b, _, _, priv = position(p, c)
        selected = read(sealed / c["id"] / "private-plan.json")
        assert selected["actions"] == c["policy"]
        with (ROOT / specs[c["id"]]["directory"] / "opponent.jsonl").open() as f:
            trace, = [row for row in map(json.loads, f) if row["ply"] == c["ply"]]
        wide, _ = compatible_boards(trace["roots"], priv[c["side"]]["observations"][-1],
                                    b.turn, tuple(selected["menu"]))
        normal = lambda fen: FowBoard(fen).fen(en_passant="fen")
        wider = {w.fen(en_passant="fen") for w in wide}
        four = [normal(f) for f in selected["roots"]]
        assert len(four) == 4 and set(four) <= wider
        roots[key] = b.fen(en_passant="fen"), [four[:1], four, sorted(wider)]
    tallies = Counter()
    unique = {}
    for j in p["jobs"]:
        key = str(j["parent"])
        with (folder / f"branch-{j['index']:04d}" / "moves.jsonl").open() as f:
            move = json.loads(next(f))["move"]
            second = next(f, None)
        if second is None:
            tallies["terminalBeforeReply"] += 1
            continue
        reply = json.loads(second)["move"]
        fen, arms = roots[key]
        event = key, move, reply
        if event not in unique:
            truth = reply_signature(fen, move, reply)
            assert truth is not None
            unique[event] = tuple(any(reply_signature(world, move, reply) == truth for world in worlds)
                                  for worlds in arms)
        hits = unique[event]
        assert hits[0] <= hits[1] <= hits[2]
        tallies["observedReplies"] += 1
        tallies.update(dict(zip(("one", "four", "fullLogged"), map(int, hits), strict=True)))
    names = ("one","four","fullLogged")
    result = dict(branches=dict(tallies), distinctReplyEvents=len(unique),
                  distinctHits={a:sum(h[i] for h in unique.values()) for i,a in enumerate(names)},
                  positions=len(roots), parentWireSha256=sha(folder / "wire-review.json"),
                  codeSha256=sha(Path(__file__)))
    target = folder / "realized-reply-coverage.json"
    if target.exists():
        assert read(target) == result
    else:
        save(target, result)
    print(json.dumps(result))


if __name__ == "__main__":
    with compute_slot("post-hoc exact reply coverage"):
        measure()
