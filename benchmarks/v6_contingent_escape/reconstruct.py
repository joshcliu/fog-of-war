"""Seal private short plans, then audit the true-board singletons with the course referee."""
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from time import monotonic

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot

BASE = ROOT/"results/sketch5-v5-hard-deadline-reserve-2026-11-19-v1/sources"
CASES = ROOT/"benchmarks/plans/sketch5-v6-level-escape-forks-2026-11-21-v1.json"
OUT = ROOT/"results/local-v6-contingent-escape-2026-11-21-v1"
NAMES = ("worlds", "immediate", "forcedByNext", "failedUnderPlan", "viewGroups", "withinWorldConflicts", "branches")


def table(probe, fens, actions):
    begin = monotonic()
    records = subprocess.check_output([probe, *actions],input="\n".join(fens)+"\n",text=True)
    result = {}
    for line in records.splitlines():
        move,*numbers = line.split()
        result[move] = dict(zip(NAMES, map(int,numbers),strict=True))
    assert list(result) == actions
    for m in result.values():
        assert 0 <= m["immediate"] <= m["forcedByNext"] <= m["failedUnderPlan"] <= m["worlds"] == len(fens)
    return dict(actions=result, elapsedSeconds=monotonic()-begin)


def private_worlds(binary, case):
    folder = ROOT/case["archive"]
    side = case["seat"]
    spec = json.loads((folder/"spec.json").read_bytes())
    with gzip.open(folder/"replay.json.gz") as f:
        frames = json.load(f)["frames"]
    prefix = []
    for i, row in enumerate(frames[:case["ply"]+1]):
        prefix.append("view "+row[side])
        if (i%2 == 0) == (side == "white"):
            prefix.append("turn "+str(row["clocks"][int(side=="black")]))
            if i < case["ply"]: prefix.append("move "+frames[i+1]["move"])
    prefix.append(f"query {case['ply']} 2261190301")
    header,*fens = subprocess.check_output([binary,side,str(spec[side+"Seed"])],
        input="\n".join(prefix)+"\n", text=True).splitlines()
    q,ply,n,k,overflow,restores = header.split()
    assert q == "Q" and int(ply) == case["ply"] and int(k) == len(fens)
    # Board labels are never needed to construct the prefix or the private worlds.
    return fens, dict(pool=int(n),sample=int(k),overflow=int(overflow),restores=int(restores))


def true_reference(board, action):
    mover = board.turn
    board = board.copy(stack=False)
    board.push(board.parse_uci(action))
    if board.is_attacked_by(not mover, board.king(mover)):
        return 1,1,1
    groups = {}
    certain = False
    for reply in referee.fow_moves(board):
        board.push(reply)
        if not board.is_attacked_by(mover, board.king(not mover)):
            seen = referee.observation(board,mover)
            safe = set()
            for m in referee.fow_moves(board):
                board.push(m)
                if not board.is_attacked_by(not mover,board.king(mover)): safe.add(m.uci())
                board.pop()
            certain |= not safe
            if seen in groups: groups[seen] &= safe
            else: groups[seen] = safe
        board.pop()
    return 0,int(certain),int(certain or any(not s for s in groups.values()))


def save(path, data):
    with path.open("x") as f:
        json.dump(data,f,indent=2,allow_nan=False)
        f.write("\n")


def main():
    cases = json.loads(CASES.read_text())["cases"]
    historical = json.loads((ROOT/"results/local-v6-level-ending-beliefs-2026-11-21-v1.json").read_bytes())["cases"]
    previous = {r["id"]: r for r in historical}
    OUT.mkdir(exist_ok=False)
    with tempfile.TemporaryDirectory() as directory:
        tmp = Path(directory)
        src = (ROOT/"benchmarks/v6_invisible_forks/pool.cpp").read_text()
        old = "describe(pool.states[i],first); first=false;"
        assert src.count(old) == 1
        (tmp/"worlds.cpp").write_text(src.replace(old,'std::cout << to_fen(pool.states[i]) << "\\n";'))
        for path,name in ((tmp/"worlds.cpp","worlds"),(Path(__file__).with_name("probe.cpp"),"probe")):
            subprocess.run(["c++","-O3","-std=c++17","-I",BASE,path,"-o",tmp/name],check=True)
        predictions = []
        for c in cases:
            worlds, receipt = private_worlds(tmp/"worlds",c)
            moves = [c["original"],c["alternative"]]
            r = table(tmp/"probe",worlds,moves)
            prior = previous[c["id"]]
            assert receipt["sample"] == prior["sample"] and receipt["pool"] == prior["pool"]
            assert all(r["actions"][m]["immediate"] == prior["riskCountByMove"][m] for m in moves)
            predictions.append(dict(id=c["id"], **receipt, **r, sampledFensSHA256=hashlib.sha256("\n".join(worlds).encode()).hexdigest()))
        save(OUT/"private.json",predictions)
        checked = []
        for c in cases:
            with gzip.open(ROOT/c["archive"]/"replay.json.gz") as f:frames=json.load(f)["frames"]
            board = referee.FowBoard()
            for fr in frames[1:c["ply"]+1]: board.push(board.parse_uci(fr["move"]))
            moves = [c["original"],c["alternative"]]
            single = table(tmp/"probe",[board.fen(en_passant="fen",promoted=True)],moves)["actions"]
            for m in moves:
                exact = true_reference(board,m)
                assert exact == tuple(single[m][k] for k in ("immediate","forcedByNext","failedUnderPlan"))
            checked.append(dict(id=c["id"],actions=single))
        save(OUT/"true-board-audit.json",checked)
    print(json.dumps(predictions))


if __name__ == "__main__":
    with compute_slot("Grade the private two-turn defense on registered escape forks"):
        main()
