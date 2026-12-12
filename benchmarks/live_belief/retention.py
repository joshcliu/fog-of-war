"""Measure exact-board retention by replaying private histories with a deliberately small ledger."""
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.live_belief.panel import event, key
from benchmarks.submission_composition.study import read, save, sha
from referee import FowBoard
import chess


def sample(cls, color, initial, events, capacity, seed, live):
    side = color == "white"
    ledger = cls([chess.STARTING_FEN], side, capacity, seed, live)
    view = initial
    for ply, (next_view, my_move) in enumerate(events, 1):
        ledger.append(*event(next_view, view, side, my_move))
        while not ledger.finished():
            ledger.advance(.1,4096)
        assert ledger.audit_queue() and ledger.size() <= capacity
        view = next_view
        if (ply % 2 == 0) == side:
            yield ply, ledger.get_by_index(list(range(ledger.size()))), ledger.live_exclusions()


def audit(cls, plan, game, seed):
    rp = read(ROOT / plan["source"] / game["arm"] / game["id"] / "game/replay.json")
    side = game["color"]
    frames = rp["frames"]
    # The ledger receives only the private board and own move. The separate truth iterator scores its output.
    events = [(f[side], f["move"] if (i%2==1) == (side=="white") else None)
              for i,f in enumerate(frames[1:-1],1)]
    runs = [sample(cls,side,frames[0][side],events,plan["stressCapacity"],seed,live) for live in (False,True)]
    truth = FowBoard()
    counts = Counter()
    last = 0
    first = {"original":None,"live":None}
    counts["turns"] = 0
    for old,new in zip(*runs,strict=True):
        i = old[0]
        assert new[0] == i
        for f in frames[last+1:i+1]:
            truth.push_uci(f["move"])
        last = i
        placement = truth.board_fen()
        identity = key(truth)
        present = []
        for name,(_,fens,_) in zip(("original","live"),(old,new)):
            has = any(key(FowBoard(f))==identity for f in fens if f.split(" ",1)[0] == placement)
            present.append(has)
            counts[name+"Truth"] += has
            counts[name+"Empty"] += not fens
            if not has and first[name] is None:
                first[name] = i
        counts["rescuedTruth"] += present == [False,True]
        counts["lostTruth"] += present == [True,False]
        counts["turns"] += 1
    return dict(counts=counts, firstMissingPly=first)


def main(path):
    p = read(path)
    for n,h in p["hashes"].items(): assert sha(ROOT/n)==h, n
    module = ROOT / p["native"]
    sys.path.insert(0,str(module))
    import fow_rust
    assert sha(next((module/"fow_rust").glob("*.so"))) == p["binarySha256"]
    source = ROOT/p["source"]
    spec = read(source/"protocol.json")
    groups = defaultdict(list)
    rows = []
    for g in spec["games"]:
        if g["arm"] != "visible" or g["stage"] != "population":
            continue
        target = source/g["arm"]/g["id"]/"game/replay.json"
        if not target.exists(): continue
        assert str(target.relative_to(ROOT)) in p["hashes"]
        for seed in p["resamplingSeeds"]:
            record = dict(id=g["id"], opponent=g["opponent"], gameSeed=g["seed"], color=g["color"],
                          samplingSeed=seed, **audit(fow_rust.BoundedBelief,p,g,seed))
            rows.append(record)
            c = record["counts"]
            groups[g["opponent"],g["seed"]].append((c["liveTruth"]-c["originalTruth"])/max(c["turns"],1))
    assert len(rows)==82
    counts = sum((Counter(r["counts"]) for r in rows),Counter())
    means = [sum(x)/len(x) for x in groups.values()]
    result = dict(rows=rows, counts=counts, seedFamilies=len(means), meanPairedDifference=sum(means)/len(means),
                  familiesBetter=sum(x>0 for x in means),familiesWorse=sum(x<0 for x in means),
                  stressCapacity=p["stressCapacity"],protocol=sha(path))
    dest = ROOT/p["output"]
    dest.mkdir(exist_ok=False)
    save(dest/"retention.json",result)
    print(dict(counts),result["meanPairedDifference"],len(groups))


if __name__=="__main__":
    with compute_slot("compare truth survival under a matched small-cap stress test"):
        main(Path(sys.argv[1]))
