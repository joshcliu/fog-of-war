"""Trace the first sustained piece loss back to the player's private belief."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import gzip
from hashlib import sha256
import json
from pathlib import Path
import shutil
from statistics import median
import subprocess
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import chess
import referee
from benchmarks.paper_clock.study import save, sha

VALUES = (0, 1, 3, 3, 5, 9, 0)
WEIGHTS = dict(zip("pnbrqk", VALUES[1:]))
SIDES = ("white", "black")


def read_game(directory, color):
    with gzip.open(directory / "replay.json.gz", "rt") as f:
        game = json.load(f)
    with gzip.open(directory / (color + ".jsonl.gz"), "rt") as f:
        trace = list(map(json.loads, f))
    return game, trace


def balance(frame, color):
    white = sum(WEIGHTS.get(c.lower(), 0) * (1 if c.isupper() else -1) for c in frame["board"])
    return white if color == "white" else -white


def order(label, case):
    return sha256(f"{label}/{case['panel']}/{case['id']}/{case['ply']}".encode()).hexdigest()


def inventory(plan):
    games, controls, events = [], [], []
    for panel, source in plan["panels"].items():
        for directory in sorted((ROOT / source).iterdir()):
            spec = json.loads((directory / "spec.json").read_text())
            if spec["arm"] != ("reserve" if panel == "population" else "candidate"):
                continue
            color = spec["color"]
            seat = SIDES.index(color)
            game, trace = read_game(directory, color)
            score = json.loads((directory / "score.json").read_text())
            base = dict(panel=panel, id=directory.name, directory=str(directory.relative_to(ROOT)),
                        seed=spec["seed"], color=color, points=score["points"], opponent=spec.get("opponent", "submitted-v5"))
            board = referee.FowBoard()
            frames = game["frames"]
            first = None
            prefix_eligible = True
            samples = []
            for ply, frame in enumerate(frames[:-1]):
                own = frames[ply + 1]["move"]
                act = board.parse_uci(own)
                if ply % 2 == seat and ply + 4 < len(frames):
                    row = trace[ply // 2] if ply // 2 < len(trace) else {}
                    prefix_eligible &= (row.get("decisionSource") == "search" and
                                        0 < row.get("positions", 0) <= 65536 and row.get("overflowUpdates") == 0)
                    eligible = prefix_eligible and row["positions"] <= 8192
                    reply = chess.Move.from_uci(frames[ply+2]["move"])
                    target = frames[ply+1]["board"][reply.to_square].lower()
                    balances = [balance(frames[ply+t], color) for t in range(5)]
                    event = target in ("n", "b", "r", "q") and max(balances[2:]) <= balances[0] - 3
                    case = dict(**base, ply=ply, action=own, eligible=eligible, positions=row.get("positions"),
                                overflow=row.get("overflowUpdates"), source=row.get("decisionSource"),
                                reply=reply.uci(), material=balances, victim=target,
                                movedVictim=act.to_square==reply.to_square,
                                attackerVisible=frame[color][reply.from_square] != "?",
                                alreadyAttacked=board.is_attacked_by(not board.turn, reply.to_square))
                    if first is None and event:
                        first = case
                    if eligible and not event:
                        samples.append(case)
                board.push(act)
            if first and first["eligible"]:
                events.append(first)
            if samples:
                controls.append(min(samples, key=lambda c: order("control", c)))
            games.append(dict(**base, first=first, eligibleControlTurns=len(samples), replay=sha(directory/"replay.json.gz")))
    selected = []
    for panel in plan["panels"]:
        for label, cases in (("event", events), ("control", controls)):
            families = set()
            for case in sorted((r for r in cases if r["panel"]==panel), key=lambda c: order(label,c)):
                if case["seed"] in families:
                    continue
                families.add(case["seed"])
                selected.append(dict(**case, label=label))
                if len(families)==10:
                    break
    return games, selected


def gain(b, move):
    victim = b.piece_type_at(move.to_square) or 0
    return VALUES[victim] + int(b.is_en_passant(move)) + (VALUES[move.promotion]-1 if move.promotion else 0)


def ref_risk(b, action):
    me = b.turn
    lose = "0-1" if me else "1-0"
    own = gain(b, action)
    a = b.copy(stack=False)
    a.push(action)
    verdict = referee.outcome(a, Counter())
    if verdict:
        return [int(verdict[0]==lose), 0, own]
    for capture in referee.fow_moves(a):
        if a.piece_type_at(capture.to_square) not in (chess.KNIGHT,chess.BISHOP,chess.ROOK,chess.QUEEN):
            continue
        cost = gain(a,capture)-own
        if cost < 3:
            continue
        c = a.copy(stack=False)
        c.push(capture)
        if referee.outcome(c,Counter()):
            continue
        recoup = 0
        for take in referee.fow_moves(c):
            if take.to_square != capture.to_square:
                continue
            z = c.copy(stack=False)
            z.push(take)
            end = referee.outcome(z,Counter())
            if not end or end[0]!=lose:
                recoup=max(recoup,gain(c,take))
        if cost-recoup>=3:
            return [0,1,own]
    return [0,0,own]


def evaluate(out, case):
    side, ply = case["color"], case["ply"]
    seat = SIDES.index(side)
    game, trace = read_game(ROOT/case["directory"],side)
    lines = []
    for i,frame in enumerate(game["frames"][:ply+1]):
        lines.append("view "+frame[side])
        if i%2==seat:
            lines.append("count "+str(trace[i//2]["positions"]))
            if i<ply:
                lines.append("move "+game["frames"][i+1]["move"])
    cmd = [out/"probe",side,str(int(order("sample",case)[:16],16))]
    raw = subprocess.run(cmd,input="\n".join(lines)+"\n",text=True,capture_output=True,timeout=180)
    if raw.returncode:
        raise RuntimeError(f"{case['id']} ply {ply} native exit {raw.returncode}: {raw.stderr}")
    header,*body=raw.stdout.splitlines()
    n,worlds=map(int,header.split())
    assert n==min(128,worlds) and worlds==case["positions"]
    samples=[]; actions={}
    for line in body:
        kind,rest=line.split(" ",1)
        if kind=="board":
            samples.append(dict(fen=rest,values={}))
        else:
            move,*vals=rest.split()
            (actions if kind=="a" else samples[-1]["values"])[move]=list(map(int,vals))
    assert len(samples)==min(2,n)
    for sample in samples:
        b=referee.FowBoard(sample["fen"])
        assert referee.observation(b,b.turn)==game["frames"][ply][side]
        assert sample["values"]=={a.uci():ref_risk(b,a) for a in referee.fow_moves(b)}
    k,m,g=actions[case["action"]]
    other=min((a for a in actions if actions[a][0]<=k and actions[a][2]>=g),
              key=lambda a:(actions[a][1],actions[a][0],-actions[a][2],a))
    result=dict(**case, n=n, samples=samples, actions=actions, alternative=other, playedMaterial=m/n,
                playedKing=k/n, reduction=(m-actions[other][1])/n, receipt=sha256(raw.stdout.encode()).hexdigest())
    save(out/(case["label"]+"-"+case["id"]+".json"),result)
    return result


def main(path):
    plan=json.loads(path.read_text())
    out=ROOT/"results"/plan["id"]
    out.mkdir(exist_ok=False)
    shutil.copyfile(path,out/"protocol.json")
    games,selection=inventory(plan)
    assert Counter(g["panel"] for g in games)=={"population":72,"head-to-head":50}
    save(out/"selection.json",selection)
    save(out/"census.json",games)
    sources=ROOT/plan["parent"]/"sources"
    subprocess.run(["c++","-O3","-std=c++17","-pthread","-I",sources,HERE/"probe.cpp","-o",out/"probe"],check=True)
    with ThreadPoolExecutor(max_workers=2) as workers:
        rows=list(workers.map(lambda case:evaluate(out,case),selection))
    panels={}
    for panel in plan["panels"]:
        groups={k:[c for c in rows if c["panel"]==panel and c["label"]==k] for k in ("event","control")}
        census=[g for g in games if g["panel"]==panel]
        panelstats={}
        for label,subset in groups.items():
            panelstats[label]=dict(cases=len(subset),medianExposure=median(c["playedMaterial"] for c in subset) if subset else None,
                reducible=sum(c["reduction"]>=0.2 for c in subset))
        ev=panelstats["event"]
        actual=[g["first"] for g in census if g["first"]]
        panels[panel]=dict(**panelstats, totalGames=len(census),withEvent=len(actual),
            movedVictims=sum(c["movedVictim"] for c in actual), unseenAttackers=sum(not c["attackerVisible"] for c in actual),
            exactEvents=sum(c["eligible"] for c in actual),
            passes=ev["cases"]>=6 and ev["medianExposure"]>=.2 and 3*ev["reducible"]>=ev["cases"])
    save(out/"summary.json",dict(panels=panels,advance=all(r["passes"] for r in panels.values()),
        hashes={str(p.relative_to(ROOT)):sha(p) for p in [path,HERE/"probe.cpp",HERE/"study.py",out/"probe",sources/"belief.cpp",sources/"runtime.hpp"]}))
    print(json.dumps(panels),flush=True)


if __name__=="__main__":
    main(Path(sys.argv[1]).resolve())
