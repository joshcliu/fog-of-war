"""Fit the distribution of opening boards conditional on one player's whole transcript."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
import math
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot


def sha(data):
    return hashlib.sha256(data).hexdigest()


def observations(entry):
    folder = ROOT / entry["folder"]
    opponent = entry["seat"]
    seat = "black" if opponent == "white" else "white"
    index = int(seat == "black")
    receipt = (folder / "receipt.json").read_bytes()
    replay = (folder / "replay.json.gz").read_bytes()
    assert sha(receipt) == entry["receipt"] and sha(replay) == entry["sha"]
    argv = json.loads(receipt)["commands"][1-index]
    assert argv[argv.index("--brain")+1].endswith("/sketch5-v5-hard-deadline-reserve-2026-11-19-v1/brain")
    assert argv[argv.index("--role")+1] == "candidate" and argv[argv.index("--rounds")+1] == "0"
    with gzip.open(folder / (seat+".jsonl.gz"), "rt") as stream:
        traces = {row["decision"]:row for row in map(json.loads, stream)}
    board = referee.FowBoard()
    history = seat[0]
    frames = json.loads(gzip.decompress(replay))["frames"]
    clean = True
    for ply, frame in enumerate(frames[:8]):
        if ply:
            move = board.parse_uci(frame["move"])
            if board.turn == (index == 0):
                history += "|a:"+move.uci()
            board.push(move)
        view = referee.observation(board,index == 0)
        assert frame[seat] == view
        history += "|o:"+view
        if ply % 2 == index:
            turn = 1+ply//2
            trace = traces.get(turn,{})
            n = trace.get("positions",0)
            clean = clean and trace.get("decisionSource") == "search" and n < 4000000 and not trace.get("overflowUpdates",0)
            if clean:
                yield turn, history, board.fen(en_passant="fen",promoted=True), n


def main(path):
    plan = json.loads(path.read_bytes())
    archive = ROOT / plan["inputs"]
    entries = json.loads(archive.read_bytes())["inputs"]
    out = ROOT / plan["output"]
    with compute_slot(plan["id"]):
        out.mkdir(exist_ok=False)
        samples = defaultdict(lambda:defaultdict(Counter))
        for e in entries:
            if e["panel"] == "fit":
                for _,key,fen,_ in observations(e):
                    samples[key][e["seed"]][fen] += 1
        table = {}
        for key, by_seed in samples.items():
            if len(by_seed) < 5:
                continue
            weights = Counter()
            for counts in by_seed.values():
                total = sum(counts.values()) * len(by_seed)
                for fen, count in counts.items():
                    weights[fen] += count/total
            assert abs(sum(weights.values())-1) < 1e-8
            table[key] = weights
        model = out / "table.tsv"
        with model.open("x") as stream:
            for key, weights in sorted(table.items()):
                for fen, p in sorted(weights.items()):
                    print(key,fen,format(p,".15g"),sep="\t",file=stream)
        result = {}
        seen = {e["seed"] for e in entries if e["panel"] == "fit"}
        for panel in ("development","heldout"):
            cell = [e for e in entries if e["panel"] == panel]
            seeds = {e["seed"] for e in cell}
            assert seen.isdisjoint(seeds)
            seen.update(seeds)
            measured = []
            for entry in cell:
                for turn,key,fen,n in observations(entry):
                    if n < 2:
                        continue
                    covered = key in table
                    prob = table[key].get(fen,0) if covered else 1/n
                    gain = math.log(.5+.5*n*prob) if covered else 0.
                    measured.append((turn,covered,gain,entry["seed"]))
            def summarize(rows):
                return dict(decisions=len(rows),covered=sum(r[1] for r in rows),
                            natsPerDecision=statistics.fmean(r[2] for r in rows) if rows else None)
            result[panel] = dict(**summarize(measured),games=len(cell),seedFamilies=len(seeds),
                                 byTurn=[summarize([r for r in measured if r[0]==t]) for t in range(1,5)])
        result["qualifies"] = all(result[panel]["covered"] >= 20 and result[panel]["natsPerDecision"]>0 for panel in ("development","heldout"))
        result.update(keys=len(table),boardEntries=sum(map(len,table.values())),fitGames=sum(e["panel"]=="fit" for e in entries),
                      modelHash=sha(model.read_bytes()),inputManifest=sha(archive.read_bytes()),protocolHash=sha(path.read_bytes()),fitCode=sha(Path(__file__).read_bytes()))
        (out/"summary.json").write_text(json.dumps(result,indent=2)+"\n")
        print(json.dumps(result))


if __name__ == "__main__":
    main(Path(sys.argv[1]))

