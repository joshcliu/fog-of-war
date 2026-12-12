"""Compare exact, ordered private updates against the frozen Fogitos v6 source."""
import gzip
import hashlib
import json
from pathlib import Path
import statistics
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[2]
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "vendor/mit-starter"))
sys.path.insert(0, str(ROOT))
import referee
from benchmarks.compute_slot import compute_slot

BASE = ROOT / "results/sketch5-v5-hard-deadline-reserve-2026-11-19-v1/sources/belief.cpp"
MATCH = ROOT / "results/sketch5-rc1-historical-replication-2026-11-19-v1/match"
OUT = ROOT / "results/local-v6-observation-filter-2026-11-20-v1"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(directory):
    assert digest(BASE) == "87f9c4c4e4f82ec7fd057548e509f6cff49bf511e8003453df54595c0e2f7dfa"
    frozen = BASE.read_text()
    update = frozen[frozen.index("int fb_observe("):frozen.index("int fb_move(")]
    old = "if(enemy)moves(s,s.turn,[&](Move m){add(apply(s,m),true,!pool.side);});"
    assert update.count(old) == 1
    new = update.replace("int fb_observe(", "int filtered_observe(")
    new = new.replace(old, (HERE / "enemy_moves.inc").read_text())
    src = directory / "probe.cpp"
    src.write_text(frozen + "\nstatic uint64_t skipped;\n" + new + (HERE / "probe.cpp").read_text())
    exe = directory / "probe"
    subprocess.run(["c++", "-O3", "-std=c++17", str(src), "-o", str(exe)], check=True)
    return exe


def replay(exe, color, ops, order, cap=4_000_000, sample=262_144):
    run = subprocess.run([str(exe), color, str(cap), str(sample), str(order)],
                         input="\n".join(ops)+"\n", text=True, capture_output=True, check=True)
    rows = []
    for line in run.stdout.splitlines():
        enemy, parents, generated, skipped, size, over, baseline, fast, rc = line.split()
        rows.append(dict(enemy=bool(int(enemy)), parents=int(parents), generated=int(generated),
                         skipped=int(skipped), size=int(size), overflow=int(over),
                         originalSeconds=float(baseline), filterSeconds=float(fast), rc=int(rc)))
    return rows


def boundaries(exe):
    cases = [
        ("4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 15", ["e5d6"]),
        ("4k3/8/8/8/3Pp3/8/8/4K3 b - d3 0 15", ["e4d3"]),
        ("r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1", ["e1g1","e1c1"]),
        ("r3k2r/8/8/8/8/8/8/R3K2R b KQkq - 0 1", ["e8g8","e8c8"]),
        ("1r2k3/P7/8/8/8/8/8/4K3 w - - 0 12",
         ["a7"+square+piece for square in ("a8","b8") for piece in "nbrq"]),
        ("4k3/8/8/8/8/8/p7/1R2K3 b - - 0 12",
         ["a2"+square+piece for square in ("a1","b1") for piece in "nbrq"])
    ]
    count = 0
    for fen, moves in cases:
        for uci in moves:
            b = referee.FowBoard(fen)
            side = not b.turn
            b.push_uci(uci)
            rows = replay(exe, "white" if side else "black", ["fen "+fen,referee.observation(b,side)], count)
            assert rows[0]["rc"] == 0
            count += 1
    return count


def private_ops(path, seat):
    with gzip.open(path, "rt") as f:
        frames = json.load(f)["frames"]
    ops = []
    for ply, frame in enumerate(frames[:33]):
        if ply == len(frames)-1:
            break
        ops.append(frame[seat])
        if ply%2 == int(seat=="black"):
            ops.append("move "+frames[ply+1]["move"])
    return ops


def main():
    OUT.mkdir(exist_ok=False)
    with tempfile.TemporaryDirectory() as temp:
        exe = build(Path(temp))
        specials = boundaries(exe)
        groups = []
        for opponent in ("adaptive","auxiliary","arena-v4"):
            for seat in ("white","black"):
                games = sorted(MATCH.glob(f"{opponent}-*-{seat}-reserve/replay.json.gz"))[:4]
                assert len(games) == 4
                for game in games:
                    rows = replay(exe, seat, private_ops(game, seat), len(groups)%2)
                    assert rows and all(r["rc"]==0 for r in rows)
                    groups.append(dict(game=str(game.relative_to(ROOT)), sha256=digest(game), updates=rows))
        # Force compression on the common starting position on Black's first turn.
        overflow_input = private_ops(MATCH/groups[0]["game"].split("/")[-2]/"replay.json.gz","black")[:2]
        over = replay(exe,"black",overflow_input,0,cap=2,sample=1)
        assert over[-1]["overflow"] == 1
        data = [r for g in groups for r in g["updates"] if r["enemy"]]
        def ratio(rows):
            return sum(r["originalSeconds"] for r in rows)/sum(r["filterSeconds"] for r in rows)
        summary = dict(source=digest(BASE), implementation={p:digest(HERE/p) for p in ("study.py","probe.cpp","enemy_moves.inc")},
            compiler=subprocess.check_output(["c++","--version"],text=True).splitlines()[0],
            fixtures=specials, overflowFixture=over[-1], streams=len(groups), enemyUpdates=len(data),
            allUpdates=sum(len(g["updates"]) for g in groups),
            generated=sum(r["generated"] for r in data), skipped=sum(r["skipped"] for r in data),
            originalSeconds=sum(r["originalSeconds"] for r in data), filterSeconds=sum(r["filterSeconds"] for r in data),
            pooledSpeedup=ratio(data), medianStreamSpeedup=statistics.median(
                ratio([r for r in g["updates"] if r["enemy"]]) for g in groups))
    (OUT/"rows.json").write_text(json.dumps(groups,indent=2)+"\n")
    (OUT/"summary.json").write_text(json.dumps(summary,indent=2)+"\n")
    print(json.dumps(summary))


if __name__ == "__main__":
    with compute_slot("v6 exact private observation filter comparison"):
        main()
