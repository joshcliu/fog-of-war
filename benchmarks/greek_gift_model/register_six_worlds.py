"""Freeze both hypothetical seats' timelines for all twelve private histories."""
from collections import Counter
from hashlib import sha256
from pathlib import Path

from benchmarks.greek_gift_model.hidden_reply_siblings import DATA, HERE, PANEL, ROOT, compute_slot, hash_file, read
from benchmarks.greek_gift_model.qualify_opening import save
from referee import FowBoard, fow_moves, make_frame, outcome, position_key


def make_cases(roster, clocks, seeds):
    cases = []
    for world, (fen, detail) in enumerate(sorted(roster["worlds"].items())):
        paths = detail["selected"]
        assert detail["histories"] == len(paths) == 2 and paths[0][0] < paths[1][0]
        for trial, (rank, moves) in enumerate(paths):
            assert rank == sha256(("six-world-teacher-path-v1|" + " ".join(moves)).encode()).hexdigest()
            board = FowBoard()
            counts = Counter({position_key(board): 1})
            prefix = [make_frame(board, clocks[0])]
            for i, move in enumerate(moves):
                assert outcome(board, counts) is None
                legal = {m.uci(): m for m in fow_moves(board)}
                if not board.turn:
                    assert move == roster["ownMoves"][str(i)]
                board.push(legal[move])
                counts[position_key(board)] += 1
                prefix.append(make_frame(board, clocks[i + 1], move))
            assert outcome(board, counts) is None
            assert board.fen(en_passant="fen", promoted=True) == fen and not board.turn
            assert [f["black"] for f in prefix] == roster["views"] and len(prefix) == 20
            seed = seeds["first"] + world * seeds["gapBetweenWorlds"] + trial * seeds["gapBetweenTrials"]
            cases.append(dict(id=f"world-{world}-history-{trial}", world=world, histories=detail["histories"],
                              pathHash=rank, fen=fen, side="black", ply=19, prefix=prefix, futureSeeds=[seed],
                              native="e6c4", expert="e8d7", postDecisionClocks=clocks[20]))
    assert len({c["pathHash"] for c in cases}) == len({c["futureSeeds"][0] for c in cases}) == len(cases) == 12
    return cases


def main():
    directory = PANEL / "earlier-worlds/six-world-teacher"
    design = HERE / "small_belief_teacher_protocol.json"
    spec = read(design)
    roster = directory / "roster.json"
    sealed = read(roster)
    assert read(directory / "audit.json")["roster"] == hash_file(roster)
    assert sealed["protocol"] == hash_file(design)
    origin = DATA / "replays/i5k0js1n.json"
    assert sealed["replay"] == hash_file(origin)
    clocks = [f["clocks"] for f in read(origin)["frames"][:21]]
    existing = ROOT / "results/local-v7-expert-escape-continuations-2026-11-22-v1/result.json"
    assert read(existing)["byOrigin"]["i5k0js1n"] >= 1 and not read(existing)["forfeits"]
    cases = directory / "cases.json"
    assert not cases.exists()
    save(cases, dict(cases=make_cases(sealed, clocks, spec["seeds"]), sealedHash=hash_file(roster),
                     protocolHash=hash_file(design)))
    old = read(ROOT / "benchmarks/plans/sketch5-v7-expert-choice-forks-2026-11-22-v1.json")
    plan = {k: old[k] for k in ("modelPython","stockfish","resources","frozenExperiment","remoteHashes")}
    lab = ROOT / old["output"] / "brain"
    assert hash_file(lab) == read(lab.parent / "build.json")["brain"]
    plan["remoteHashes"][str(lab.relative_to(ROOT))] = hash_file(lab)
    for file in ("expert_choice_study.py","build_expert_forks.py"):
        dep = str((HERE / file).relative_to(ROOT))
        assert hash_file(ROOT / dep) == old["hashes"][dep]
    paths = [design, roster, cases, HERE/"six_world_study.py", HERE/"small_belief_worlds.py", Path(__file__),
             HERE/"expert_choice_study.py", HERE/"audit_expert_forks.py", HERE/"build_expert_forks.py",
             ROOT/"scripts/remote_worker.py", ROOT/"scripts/remote_compute.py"]
    plan.update(id=spec["id"], output="results/"+spec["id"], laboratory=str(lab.relative_to(ROOT)),
                roster=str(cases.relative_to(ROOT)), design=str(design.relative_to(ROOT)),
                hashes={str(p.relative_to(ROOT)):hash_file(p) for p in paths})
    for k in plan["hashes"].keys() & plan["remoteHashes"].keys():
        assert plan["hashes"][k] == plan["remoteHashes"].pop(k)
    target = ROOT / "benchmarks/plans" / (spec["id"]+".json")
    assert not target.exists()
    save(target, plan)


if __name__ == "__main__":
    with compute_slot("Construct the six-world paired continuations"):
        main()
