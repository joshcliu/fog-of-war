"""Price disclosure of the unseen last move in the archived three-ply opening."""
from collections import defaultdict
import json
import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock.study import save, sha


def score(tree, book, leaves):
    white_responses = {(row["first"],row["afterOwn"],row["beforeSecond"]): row["actions"]
                       for row in book["responses"]}
    black_values = defaultdict(lambda: defaultdict(float))
    private = defaultdict(lambda: defaultdict(lambda: defaultdict(float)))
    disclosed = defaultdict(lambda: defaultdict(dict))
    for history,black,white,fen,_ in tree["leaves"]:
        first = history[0]
        value = math.tanh(leaves[fen]/400)
        prob = book["first"].get(first,0)
        if prob:
            policy = white_responses[tuple(history)]
            assert abs(sum(policy.values())-1)<1e-8
            black_values[first][black] += value*policy.get(white,0)
        prior = book["black"].get(black,0)
        if prior:
            private[first][tuple(history)][white] += prior*value
            disclosed[first][black][white] = value

    # Black responds to a fixed White policy. A smaller White value is better for Black.
    blind = {b:sum(prob*black_values[w][b] for w,prob in book["first"].items()) for b in tree["black"]}
    public_best = min(blind,key=blind.get)
    informed = {w:min(black_values[w],key=black_values[w].get) for w in book["first"]}
    informed_score = sum(prob*black_values[w][informed[w]] for w,prob in book["first"].items())
    # White picks its first move before Black acts in both arms. Only the second decision gains information.
    recall_score = {w:sum(max(moves.values()) for moves in groups.values()) for w,groups in private.items()}
    reveal_score = {w:sum(book["black"][b]*max(moves.values()) for b,moves in groups.items())
                    for w,groups in disclosed.items()}
    assert set(recall_score)==set(reveal_score)==set(tree["first"])
    assert all(reveal_score[w]+1e-12>=recall_score[w] for w in tree["first"])
    assert blind[public_best]+1e-12>=informed_score
    weighted = lambda scores: sum(p*scores[w] for w,p in book["first"].items())
    return dict(black=dict(fog=-blind[public_best],withWhiteMove=-informed_score,
                           informationGain=blind[public_best]-informed_score,bestFogReply=public_best,
                           bestRepliesByDisclosedMove=informed),
                white=dict(fog=max(recall_score.values()),withBlackMove=max(reveal_score.values()),
                           informationGain=max(reveal_score.values())-max(recall_score.values()),
                           gainWithFrozenOpeningMix=weighted(reveal_score)-weighted(recall_score),
                           byOwnFirstMove={w:dict(fog=recall_score[w],withDisclosure=reveal_score[w])
                                           for w in tree["first"]}))


if __name__ == "__main__":
    plan_path = ROOT/"benchmarks/plans/local-v6-hidden-reply-value-2026-11-21.json"
    plan = json.loads(plan_path.read_bytes())
    with compute_slot(plan["id"]):
        for k,v in plan["inputs"].items():
            assert sha(ROOT/k)==v,k
        folder = ROOT/plan["archive"]
        load = lambda f: json.loads((folder/f).read_bytes())
        tree,book = load("tree.json"),load("book.json")
        report={str(d):score(tree,book,load(f)) for d,f in [(4,"leaf-fit.json"),(8,"leaf-test.json")]}
        original=load("summary.json")
        assert len(tree["leaves"])==8902 and original["blackInfosets"]==1
        for side in ("white","black"):
            assert abs(report["8"][side]["fog"]+original["comparisons"]["black" if side=="white" else "white"]["guaranteedUtility"])<1e-7
        out=ROOT/plan["output"]
        if out.exists(): raise FileExistsError(out)
        save(out,dict(leaves=len(tree["leaves"]),utility="tanh(Stockfish centipawns / 400) from the acting side",
                      depths=report,design=sha(plan_path),code=sha(Path(__file__))))
