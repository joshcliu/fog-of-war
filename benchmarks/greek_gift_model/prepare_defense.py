"""Export the defender's private wire to Linux and keep the referee labels on the Mac."""
from hashlib import sha256
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.greek_gift_model.qualify_opening import DATA, HERE, OUT, compute_slot, read, save
from benchmarks.public_policy.private_stream import export_actor
from referee import FowBoard, fow_moves, observation

DESIGN = HERE / "defense_replay_protocol.json"
INPUT = OUT / "private-defense-wire.json"
LABELS = OUT / "private-defense-truth.json"


def hash_file(path):
    return sha256(path.read_bytes()).hexdigest()


def prepare_game(game, side):
    frames = game["frames"]
    rows = export_actor(game, side)
    board = FowBoard()
    turns = []
    truth = []
    for ply, frame in enumerate(frames[:-1]):
        if ("white" if board.turn else "black") == side:
            features = rows[len(turns)]["features"]
            move = frames[ply+1]["move"]
            assert move == rows[len(turns)]["target"]
            assert frame[side] == observation(board, board.turn) == features["view"]
            views = [f[side] for f in frames[max(0,ply-1):ply+1]]
            turns.append(dict(views=views, clock=features["clock"], committed=move, ply=ply))
            if ply and views[0] == views[1]:
                defender = board.turn
                legal = fow_moves(board)
                assert set(features["legal"]) == {m.uci() for m in legal}
                attacked = board.is_attacked_by(not defender, board.king(defender))
                loses = []
                for candidate in legal:
                    board.push(candidate)
                    if board.is_attacked_by(board.turn, board.king(defender)):
                        loses.append(candidate.uci())
                    board.pop()
                truth.append(dict(ply=ply,decision=len(turns),attacked=attacked,
                                  loses=sorted(loses),legal=sorted(features["legal"])))
        board.push(board.parse_uci(frames[ply+1]["move"]))
    assert len(turns) == len(rows)
    return turns, truth


def main():
    design = read(DESIGN)
    cohort = read(OUT/"v30-hidden-checks.json")["games"]
    wires = {}
    truth = {}
    for ref in cohort:
        gid = ref["id"]
        path = DATA/"replays"/(gid+".json")
        assert hash_file(path) == ref["sha256"]
        game = read(path)
        assert game["timeControl"] == {"baseSeconds":180, "incrementSeconds":2}
        side = "black" if ref["side"] == "white" else "white"
        turns, truth[gid] = prepare_game(game, side)
        wires[gid] = dict(side=side, seed=int.from_bytes(sha256(("gg-defense:"+gid).encode()).digest()[:7],"big"),
                          turns=turns)
    assert len(wires) == 80 and sum(w["side"]=="black" for w in wires.values()) == 40
    save(INPUT,wires)
    save(LABELS,truth)
    prior = read(ROOT/"benchmarks/plans/sketch5-v7-greek-opening-response-2026-11-21-v2.json")
    pin = lambda path: str(path.relative_to(ROOT))
    names = [INPUT,DESIGN,Path(__file__).resolve(), HERE/"defense_worker.py",
             ROOT/"benchmarks/misty_thp/launch.py",ROOT/"scripts/remote_compute.py",ROOT/"scripts/remote_worker.py"]
    plan = {k:prior[k] for k in ("stockfish","frozenExperiment","modelPython","remoteHashes")}
    plan.update(id=design["id"],output="results/"+design["id"],wire=pin(INPUT),truthHash=hash_file(LABELS),
                hashes={pin(p):hash_file(p) for p in names},resources=dict(prior["resources"],maximumWorkers=40))
    plan_path = ROOT/"benchmarks/plans"/(design["id"]+".json")
    save(plan_path,plan)
    print(len(wires),"private streams,",sum(len(t["turns"]) for t in wires.values()),"decisions,",
          sum(len(a) for a in truth.values()),"unchanged-view turns")


if __name__=="__main__":
    with compute_slot("Freeze the Greek Gift defender's Linux inputs and separate referee labels"):
        main()
