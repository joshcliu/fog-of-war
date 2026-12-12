"""Measure both players' exact private supports for paired, legal opening interventions."""
from collections import Counter, defaultdict
from functools import lru_cache
import gzip
import json
import math
from pathlib import Path
from statistics import mean, median
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.paper_clock.study import save, sha
from benchmarks.v5_deadline_reserve.study import read
from benchmarks.v6_opening_plans.policy import PLANS

PLAN = ROOT / "benchmarks/plans/local-v6-opening-information-balance-2026-11-19.json"
PROBE = ROOT / "results/local-v5-private-endings-2026-11-19-v1/rook-case/private_boards"


def histories(p):
    sources = defaultdict(dict)
    def register(panel, case, digest):
        path = ROOT / case["path"]
        assert sha(path) == digest
        if path.suffix == ".gz":
            with gzip.open(path, "rt") as stream:
                game = json.load(stream)
        else:
            game = read(path)
        moves = tuple(frame["move"] for frame in game["frames"][1:6:2])
        sources[panel][path.parent.name + "/" + path.name] = moves
    for game in read(ROOT / p["sources"][0])["games"]:
        register("leader",game,game["sha256"])
    for game in read(ROOT / p["sources"][1]):
        if game["side"] == "black" and game["panel"].endswith("-reserve"):
            register("linux",game,game["hash"])
    assert len(sources["leader"]) == 80 and len(sources["linux"]) == 72
    return sources


@lru_cache(maxsize=512)
def worlds(side, transcript):
    result = subprocess.check_output([PROBE,side], input="\n".join([*transcript,"end"])+"\n", text=True)
    states = frozenset(result.splitlines())
    assert states and len(states) == len(result.splitlines())
    return states


def intervene(white, black):
    board = referee.FowBoard()
    repetitions = Counter([referee.position_key(board)])
    transcripts = {side:[referee.observation(board, side=="white")] for side in ("white","black")}
    if len(white) < 3:
        return {"excluded":"incomplete original White triple"}
    for i, uci in enumerate((white[0],black[0],white[1],black[1],white[2]),1):
        moves = {m.uci():m for m in referee.fow_moves(board)}
        if uci not in moves:
            return {"excluded":"illegal","ply":i,"action":uci}
        side = "white" if board.turn else "black"
        transcripts[side].append("move "+uci)
        board.push(moves[uci])
        repetitions[referee.position_key(board)] += 1
        terminal = referee.outcome(board,repetitions)
        if terminal:
            return {"excluded":"terminal","ply":i,"outcome":terminal}
        for side in transcripts:
            transcripts[side].append(referee.observation(board,side=="white"))
    truth = board.fen(en_passant="fen")
    row = {}
    for side, transcript in transcripts.items():
        states = worlds(side,tuple(transcript))
        assert truth in states, (truth, side, next(iter(states)))
        placements = len({s.split()[0] for s in states})
        row[side] = dict(states=len(states), diagrams=placements, logSupport=math.log2(placements))
    row["net"] = row["white"]["logSupport"]-row["black"]["logSupport"]
    return row


def summarize(rows):
    if not rows:
        return {"triples":0}
    means = {arm:{side:mean(r[arm][side]["logSupport"] for r in rows) for side in ("black","white")}
             for arm in PLANS}
    delta = [r["caro"]["net"]-r["fianchetto"]["net"] for r in rows]
    return dict(triples=len(rows),meanLogSupport=means,meanNetCaroGain=mean(delta),
                medianNetCaroGain=median(delta),positive=sum(v>0 for v in delta),
                equal=sum(v==0 for v in delta),negative=sum(v<0 for v in delta))


def main():
    protocol = read(PLAN)
    out = ROOT / "results" / protocol["id"]
    out.mkdir(exist_ok=False)
    sources = histories(protocol)
    distinct = sorted(set().union(*(set(v.values()) for v in sources.values())))
    table = {moves:{a:intervene(moves,black) for a,black in PLANS.items()} for moves in distinct}
    reports = {}
    for panel, data in sources.items():
        freq = Counter(data.values())
        zipped = [(m,table[m]) for m in freq if all("excluded" not in r for r in table[m].values())]
        reports[panel] = dict(totalGames=len(data), distinct=len(freq), eligibleGames=sum(freq[m] for m,r in zipped),
                              unique=summarize([r for m,r in zipped]),
                              weighted=summarize([r for m,r in zipped for _ in range(freq[m])]))
    summaries = [p["unique"] for p in reports.values()]
    gain = [p.get("meanNetCaroGain",0) for p in summaries]
    passed = min(x["triples"] for x in summaries)>=12 and (min(gain)>=1 or max(gain)<=-1)
    save(out / "interventions.json", [dict(white=m,plans=r) for m,r in table.items()])
    save(out / "sources.json",sources)
    save(out / "report.json",dict(sources=reports,mechanismGate=passed,protocol=sha(PLAN),
         implementation=sha(Path(__file__)),enumerator=sha(PROBE),matches=sha(out/"sources.json"),
         interventions=sha(out/"interventions.json"),sourceHashes={s:sha(ROOT/s) for s in protocol["sources"]}))
    print(json.dumps(reports), "mechanism gate", passed)


if __name__=="__main__":
    with compute_slot("Exact private supports for both players at the opening handoff"):
        main()
