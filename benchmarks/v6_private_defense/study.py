"""Run and independently grade the prespecified private-defense opportunity survey."""
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.defensive_time.common_escape import action_risk
from benchmarks.v6_counteropening.grade_routes import load_roster

HERE = Path(__file__).resolve().parent
OUT = ROOT / "results/local-v6-private-defense-opportunities-2026-11-21-v1"
SOURCE = ROOT / "results/sketch5-v5-hard-deadline-reserve-2026-11-19-v1/sources"


def hashfile(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(name, doc):
    with (OUT / name).open("x") as stream:
        json.dump(doc, stream, indent=2, sort_keys=True)
        stream.write("\n")


def probe(games, binary):
    lines = []
    for index, game in enumerate(games):
        white = game.defender == "white"
        plies = min(10, len(game.frames) - 1)
        lines.append(f"{index} {int(white)} {plies}")
        for ply in range(plies):
            move = game.frames[ply+1]["move"] if ply % 2 == int(not white) else "-"
            lines.append(game.frames[ply][game.defender] + " " + move)
    proc = subprocess.run([binary], input="\n".join(lines)+"\n", text=True, capture_output=True)
    if proc.returncode:
        raise RuntimeError(proc.stderr)
    rows = []
    for line in proc.stdout.splitlines():
        gid, ply, move, status, *rest = line.split("\t")
        game = games[int(gid)]
        row = dict(id=game.name, color=game.defender, seed=game.seed, ply=int(ply), move=move, status=status)
        if rest:
            n, uloss, uconflict, aloss, aconflict, alternatives, *fens = rest
            assert len(fens) == int(n) and len(set(fens)) == len(fens)
            row.update(roots=fens, risk=[float(x) for x in (uloss, uconflict, aloss, aconflict)],
                       alternatives=[] if alternatives == "-" else sorted(alternatives.split(",")))
        rows.append(row)
    return rows


def verify(r, game):
    side = game.defender == "white"
    view = game.frames[r["ply"]][game.defender]
    for fen in r["roots"]:
        board = referee.FowBoard(fen)
        assert board.turn == side and referee.observation(board, side) == view
        assert referee.chess.Move.from_uci(r["move"]) in referee.fow_moves(board)
    values = action_risk(r["roots"], r["move"])["weights"]
    expected = [values[k][stat] for k in ("uniform", "attacking") for stat in ("loss", "conflict")]
    assert all(abs(a-b) < 1e-8 for a,b in zip(r["risk"], expected))
    if r["alternatives"]:
        alternative = action_risk(r["roots"], r["alternatives"][0])["weights"]
        assert max(group["loss"] for group in alternative.values()) < 1e-8
    board = referee.FowBoard()
    for frame in game.frames[1:r["ply"]+1]:
        board.push_uci(frame["move"])
    assert board.fen(en_passant="fen", promoted=True) in r["roots"]


def score(games, rows):
    indexed = {g.name:g for g in games}
    flagged = [r for r in rows if r["status"] == "flag"]
    opportunities = [r for r in flagged if r["alternatives"]]
    cases = {r["id"] for r in opportunities}
    failed = [g for g in games if g.original_winner == "unfinished"]
    available = sum((.5 if g.original_winner == "draw" else float(g.original_winner != g.defender))
                    for g in games if g.name in cases and g.original_winner != "unfinished")
    statuses = Counter(r["status"] for r in rows)
    sizes = Counter(str(len(r["roots"])) for r in rows if "roots" in r)
    flagged_sizes = Counter(str(len(r["roots"])) for r in opportunities)
    unique = {(r["color"], tuple(r["roots"]), r["move"]):r for r in flagged}
    controls = [r for r in rows if r["status"] == "scored"]
    controls.sort(key=lambda r: hashlib.sha256((r["id"]+str(r["ply"])).encode()).digest())
    cross_checks = list(unique.values()) + controls[:8]
    for r in cross_checks:
        verify(r, indexed[r["id"]])
    seeds = len({r["seed"] for r in opportunities})
    return dict(seats=len(games), eligibleTurns=len(rows), status= dict(statuses), scoredByRoots=sizes,
                opportunityDecisionsByRoots=flagged_sizes, flaggedDecisions=len(flagged), opportunityDecisions=len(opportunities),
                opportunitySeats=len(cases), opportunitySeedFamilies=seeds, availableTerminalPoints=available,
                unfinishedSeats=len(failed), verifiedDistinctFlags=len(unique), verifiedControls=min(8,len(controls)),
                passes=len(cases)>=5 and seeds>=4 and available>=4)


def motivating(binary):
    from benchmarks.v6_counteropening.grade_routes import Game
    import gzip
    directory=ROOT/"results/sketch5-v6-terminal-opening-search-2026-11-21-v2/first/first-2141320108-white-e2e4"
    frames=json.loads(gzip.decompress((directory/"replay.json.gz").read_bytes()))["frames"][:6]
    game=Game("control",0,"white",frames,"black",len(frames)-1)
    r=next(r for r in probe([game],binary) if r["ply"]==4)
    verify(r,game)
    assert len(r["roots"]) == 1 and abs(r["risk"][1]-1/45)<1e-8
    assert len(r["alternatives"]) == 26 and "b1c3" in r["alternatives"]
    return r


def main():
    with compute_slot("Enumerate common king defenses from the frozen seat's private openings"):
        OUT.mkdir(exist_ok=False)
        binary = OUT/"probe"
        subprocess.run(["c++","-O3","-std=c++17","-I",str(SOURCE),str(HERE/"probe.cpp"),"-o",str(binary)],check=True)
        save("control.json",motivating(binary))
        training = load_roster(False)
        heldout = load_roster(True)
        assert {g.seed for g in training}.isdisjoint(g.seed for g in heldout)
        report = {}
        for label, games in (("historical",training),("heldout",heldout)):
            rows = probe(games,binary)
            save(label+"-decisions.json",rows)
            report[label]=score(games,rows)
        report["hashes"]={p.name:hashfile(p) for p in [binary,HERE/"probe.cpp",Path(__file__),HERE/"design.md",SOURCE/"belief.cpp"]}
        save("summary.json",report)
        print(json.dumps(report))

if __name__ == "__main__":
    main()

