"""Build real hidden-history pairs with identical inputs for the player we want to train."""
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations, islice
from pathlib import Path
import json
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.contextual_search.fork_origins import export, packets
from benchmarks.correction_returns.branch import position
from benchmarks.submission_composition.study import read, save, sha
from referee import fow_moves

DESIGN = ROOT / "benchmarks/plans/native-hidden-history-twins-2026-11-16-v1.json"


def first_return(folder, case):
    with (folder / "moves.jsonl").open() as stream:
        moves = [json.loads(line) for line in islice(stream, 3)]
    if len(moves) < 3:
        return None
    views = []
    for direction, packet in packets(folder / case["side"]):
        if direction == "input" and packet.get("op") == "observe":
            views.append(packet["observation"])
        if direction == "output" and "row" in packet:
            assert packet["ply"] == case["ply"] + 2 and len(views) == 2
            assert views[-1] == packet["observation"] and moves[2]["move"] == packet["move"]
            row = packet["row"]
            if row["source"] not in ("search", "search_checkpoint") or row.get("error") or not row.get("roots"):
                return None
            guard = row.get("kingGuard") or {}
            values = guard.get("values") or row.get("values") or {}
            menu = sorted(packet["legal"])
            rival = sorted((m for m in menu if m != packet["move"] and isinstance(values.get(m), (int,float))),
                           key=lambda m: (-values[m], m))
            if not rival:
                return None
            return dict(views=views, menu=menu, move=packet["move"], rival=rival[0], reply=moves[1]["move"],
                        clock=moves[1]["clocks"][int(case["side"] == "black")])
    return None


def discover(design, protocols):
    held = read(ROOT / design["exclude"])["cases"].values()
    held_openings = {c["opening"] for c in held}
    held_seeds = {c["originSeed"] for c in held}
    counts = Counter()
    eligible = []
    for study, plan in protocols.items():
        groups = defaultdict(list)
        for job in plan["jobs"]:
            groups[job["parent"], job["action"], job["opponent"]].append(job)
        for (parent, action, defender), jobs in groups.items():
            case = plan["cases"][str(parent)]
            prefix = read(ROOT / plan["discovery"] / case["id"] / "prefix.json")
            if len(prefix) < 8:
                continue
            opening = sha256(" ".join(x["move"] for x in prefix[:8]).encode()).hexdigest()
            if opening in held_openings or case["originSeed"] in held_seeds:
                counts["excludedGroups"] += 1
                continue
            rows = []
            for job in sorted(jobs, key=lambda j: j["repeat"]):
                row = first_return(ROOT / plan["output"] / f"branch-{job['index']:04d}", case)
                if row:
                    rows.append((job["index"], row))
            for (ia,a),(ib,b) in combinations(rows,2):
                counts["compared"] += 1
                if a["reply"] == b["reply"]:
                    continue
                counts["differentEnemyMove"] += 1
                if a["views"] != b["views"] or a["menu"] != b["menu"] or a["clock"] != b["clock"]:
                    continue
                key = json.dumps([study,parent,action,defender,ia,ib]).encode()
                eligible.append(dict(study=study, parent=parent, firstAction=action, opponent=defender,
                    branches=[ia,ib], native=[a["move"],b["move"]], actions=[a["move"],a["rival"]],
                    replies=[a["reply"],b["reply"]], views=[a["views"],b["views"]], seed=case["originSeed"],
                    side=case["side"], opening=opening, rank=sha256(key).hexdigest()))
    return eligible, counts


def build_manifest(design, protocols, out, selected):
    cases = export(out, selected, protocols)
    for twin, pair in enumerate(selected):
        pair_cases = [cases[str(2*twin+i)] for i in (0,1)]
        evidence = []
        for case in pair_cases:
            case["actions"] = pair["actions"]
            case["rootSeconds"] = pair_cases[0]["rootSeconds"]
            board, _, clocks, private = position({"discovery": design["origins"]}, case)
            assert set(case["actions"]) <= {m.uci() for m in fow_moves(board)}
            side = case["side"]
            other = "black" if side == "white" else "white"
            evidence.append((private[side], private[other]["ownMoves"], board.fen()))
        assert evidence[0][0] == evidence[1][0] and evidence[0][1] != evidence[1][1] and evidence[0][2] != evidence[1][2]
    save(out / "cases.json", cases)
    template = read(ROOT / design["exclude"])
    plan = {k: template[k] for k in ("python","payload","nativePython","resources","rosterPlan","resourceProfile",
        "branchWallSeconds","wallSeconds","gpus","opponents","maxSuffixPlies","remoteHashes")}
    plan.update(id=design["remote"], output="results/" + design["remote"], discovery=design["origins"],
                cases=cases, design=str(DESIGN.relative_to(ROOT)), seedBase=design["seedBase"], repeats=2,
                runner="benchmarks/contextual_search/hidden_twin_returns.py")
    jobs = []
    for c in cases.values():
        for oi,op in enumerate(plan["opponents"]):
            for rep in (0,1):
                seed = plan["seedBase"] + c["family"]*32 + oi*8 + rep*2
                for action in (0,1):
                    jobs.append(dict(parent=c["index"], repeat=rep, opponent=op, action=action, seed=seed))
    random.Random(plan["seedBase"]).shuffle(jobs)
    pilots = []
    for side, op in (("white","release"),("black","misty-resolve")):
        parent = next(c["index"] for c in cases.values() if c["side"] == side)
        pilots.extend(sorted((j for j in jobs if j["parent"] == parent and j["repeat"] == 0 and j["opponent"] == op),
                             key=lambda j:j["action"]))
    assert len(pilots) == 4 and len(jobs) == len(selected)*16
    plan["jobs"] = [dict(index=i, **j) for i,j in enumerate(pilots + [j for j in jobs if j not in pilots])]
    pins = {k:v for k,v in template["hashes"].items() if k.startswith(("benchmarks/", "research/", "scripts/", "vendor/"))}
    assert all(sha(ROOT / k) == v for k,v in pins.items())
    files = [DESIGN, Path(__file__), ROOT / plan["runner"], *out.rglob("*.json")]
    plan["hashes"] = {**pins, **{str(p.relative_to(ROOT)):sha(p) for p in files}}
    save(ROOT / "benchmarks/plans" / (plan["id"] + ".json"), plan)


def main():
    design = read(DESIGN)
    out = ROOT / design["origins"]
    out.mkdir(exist_ok=False)
    protocols = {s:read(ROOT / "results" / s / "protocol.json") for s in design["sources"]}
    eligible, counts = discover(design, protocols)
    selected = []
    openings, seeds, colors = set(), set(), Counter()
    for item in sorted(eligible, key=lambda item: item["rank"]):
        if item["opening"] in openings or item["seed"] in seeds or colors[item["side"]] >= 12:
            continue
        selected.append(item)
        openings.add(item["opening"])
        seeds.add(item["seed"])
        colors[item["side"]] += 1
    passed = len(selected) >= 12 and len(colors) == 2
    coverage = dict(**counts, eligible=len(eligible), families=len(selected), colors=colors,
                    sameNativeChoices=sum(f["native"][0]==f["native"][1] for f in selected),
                    sufficient=passed, design=sha(DESIGN))
    save(out / "coverage.json", coverage)
    save(out / "selection.json", selected)
    if passed:
        build_manifest(design, protocols, out, selected)
    print(coverage, flush=True)


if __name__ == "__main__":
    with compute_slot("qualify multi-history native teacher data"):
        main()
