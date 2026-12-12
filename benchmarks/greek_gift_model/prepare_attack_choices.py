"""Freeze only the historical attacker's private wire for the established v7 replay worker."""
from hashlib import sha256
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.greek_gift_model.prepare_defense import DATA, HERE, OUT, compute_slot, hash_file, prepare_game, read, save


def main():
    design = HERE/"attack_choices_protocol.json"
    name = read(design)["id"]
    wire = OUT/"private-attack-choices-wire.json"
    wires = {}
    for ref in read(OUT/"v30-hidden-checks.json")["games"]:
        gid, side = ref["id"], ref["side"]
        replay = DATA/"replays"/(gid+".json")
        assert hash_file(replay) == ref["sha256"]
        game = read(replay)
        assert game[side] == "Greek Gift" and game[side+"Version"] == 30
        turns, _ = prepare_game(game, side)
        seed = int.from_bytes(sha256(("gg-attack:"+gid).encode()).digest()[:7], "big")
        wires[gid] = dict(side=side, seed=seed, turns=turns)
    assert len(wires) == 80 and sum(w["side"] == "white" for w in wires.values()) == 40
    save(wire, wires)
    old = read(ROOT/"benchmarks/plans/sketch5-v7-greek-private-defense-2026-11-22-v1.json")
    plan = {k:old[k] for k in ("stockfish", "frozenExperiment", "modelPython", "remoteHashes", "resources")}
    local = [design, wire, Path(__file__).resolve(), HERE/"prepare_defense.py", HERE/"defense_worker.py",
             ROOT/"benchmarks/misty_thp/launch.py", ROOT/"scripts/remote_worker.py", ROOT/"scripts/remote_compute.py"]
    plan.update(id=name, output="results/"+name, wire=str(wire.relative_to(ROOT)),
                hashes={str(p.relative_to(ROOT)):hash_file(p) for p in local})
    save(ROOT/"benchmarks/plans"/(name+".json"), plan)
    print(len(wires), "games,", sum(len(w["turns"]) for w in wires.values()), "decisions")


if __name__ == "__main__":
    with compute_slot("Freeze Greek Gift decision histories for v7"):
        main()
