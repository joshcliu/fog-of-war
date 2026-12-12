"""Register paired terminal tests of a previously sealed conditional second move."""
from collections import Counter
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
from referee import observation
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.strategic_options.policy import safe_menu
from benchmarks.strategic_options.reachable_views import OUT as FORECAST
from benchmarks.strategic_options.reply_forecasts import PLAN
from benchmarks.submission_composition.study import read, save, sha

DESIGN = Path(__file__).with_name("plan-follow-through.json")
LOCAL = ROOT / "results/local-history-plan-follow-through-2026-11-17-v1"
SEED = 847177000


def lookup(folder, case, policy):
    side = case["side"]
    views = []
    with (folder / side / "private-rpc.jsonl").open() as stream:
        for raw in stream:
            event = json.loads(raw)
            if event["direction"] != "input":
                continue
            request = event["value"]
            if request.get("op") == "observe":
                views.append(request["observation"])
            elif request.get("op") == "play":
                assert len(views) == 2
                output = json.loads(next(stream))
                assert output["direction"] == "output"
                reply = output["value"]
                row = reply["row"]
                assert reply["ply"] == case["ply"]+2 and reply["observation"] == views[1]
                rec = policy.get("|".join(views))
                if not rec: return "unseen", None
                if rec[0] == row["move"]: return "agreed", None
                if rec[0] not in safe_menu(row): return "guard veto", None
                assert rec[0] in reply["legal"]
                return "eligible", dict(actions=[row["move"],rec[0]], views=views, mass=rec[1], digest=row["digest"])
    return "no next turn", None


def register():
    design = read(DESIGN)
    parent = read(PLAN)
    root = ROOT / parent["output"]
    assert (root / "challenger-review.json").exists() and not (root / "failure.json").exists()
    tables = read(FORECAST / "policies.json")
    assert sha(FORECAST / "policies.json") == read(FORECAST / "protocol.json")["policyHash"]
    candidates = {}
    counts = Counter()
    for j in parent["jobs"]:
        if j["action"] != 1: continue
        key = str(j["parent"])
        c = parent["cases"][key]
        folder = root / f"branch-{j['index']:04d}"
        reason, rec = lookup(folder, c, tables[key]["full"][c["actions"][1]])
        counts[reason] += 1
        if rec:
            rank = sha256(f"{design['id']}/{key}/{j['index']}".encode()).hexdigest()
            if key not in candidates or rank < candidates[key][0]:
                candidates[key] = (rank,c,j,rec,folder)
    colors = {s:sorted((v for v in candidates.values() if v[1]["side"] == s),key=lambda v:v[0])
              for s in ["white","black"]}
    n = min(8, *(len(v) for v in colors.values()))
    LOCAL.mkdir(exist_ok=False)
    save(LOCAL/"supply.json", dict(counts=counts, distinct={s:len(v) for s,v in colors.items()},
        balancedFamilies=n*2, qualified=n>=4, protocolHash=sha(DESIGN), forecastHash=sha(FORECAST/"policies.json")))
    print("Follow-through supply",dict(counts),{s:len(v) for s,v in colors.items()})
    if n < 4:
        return
    selected = [v for pair in zip(colors["white"][:n],colors["black"][:n],strict=True) for v in pair]
    origins = LOCAL / "origins"
    remote = {k:v for k,v in parent["remoteHashes"].items() if k.endswith(("manifest.json","fogitos-v5.zip"))}
    cases = {}
    for ix, (_, c, old, rec, folder) in enumerate(selected):
        board, _, clocks, both = position(parent,c)
        with (folder/"moves.jsonl").open() as stream:
            events = [json.loads(next(stream)) for _ in range(3)]
        assert events[0]["move"] == c["actions"][1] and events[2]["move"] == rec["actions"][0]
        prefix = read(ROOT/parent["discovery"]/c["id"]/"prefix.json")
        for k,e in enumerate(events[:2]):
            idx = int(not board.turn)
            mover = "black" if idx else "white"
            both[mover]["ownMoves"][str(c["ply"]+k)] = e["move"]
            board.push_uci(e["move"])
            clocks[idx] += 2 - e["elapsed"]
            assert clocks == e["clocks"]
            prefix.append(dict(move=e["move"],elapsed=e["elapsed"]))
            for side,h in both.items():
                h["observations"].append(observation(board, side=="white"))
                h["clock"] = clocks[int(side=="black")]
            assert both[c["side"]]["observations"][-1] == rec["views"][k]
        ident = f"origin-{ix:03d}"
        save(origins/ident/"prefix.json",prefix)
        for side,h in both.items(): save(origins/ident/(side+"-private.json"),h)
        case = dict(index=ix,id=ident,side=c["side"],ply=c["ply"]+2,originSeed=c["originSeed"],
            native=rec["actions"][0],actions=rec["actions"],rootSeconds=events[2]["elapsed"],opening=c["opening"],
            sourceFolder=str(folder.relative_to(ROOT)),proposal=dict(parent=c["index"],sourceBranch=old["index"],
            first=events[0]["move"],reply=events[1]["move"],mass=rec["mass"],guardDigest=rec["digest"]))
        assert position(dict(discovery=str(origins.relative_to(ROOT))),case)[0].fen() == board.fen()
        cases[str(ix)] = case
        for f in (folder/"moves.jsonl",folder/c["side"]/"private-rpc.jsonl"):
            remote[str(f.relative_to(ROOT))] = sha(f)
    jobs = [dict(parent=c["index"],action=a,repeat=r,opponent=op,seed=SEED+128*c["index"]+16*o+2*r)
            for c in cases.values() for o,op in enumerate(parent["opponents"]) for r in (0,1) for a in (0,1)]
    seeds = {j["seed"] for j in jobs}
    for file in (ROOT/"benchmarks/plans").glob("*.json"):
        if str(SEED) in file.read_text():
            other = read(file)
            if isinstance(other,dict):
                assert not any(isinstance(j,dict) and j.get("seed") in seeds for j in other.get("jobs",[]))
    random.Random(SEED).shuffle(jobs)
    pilot = sorted((j for j in jobs if j["parent"]==j["repeat"]==0),
                   key=lambda j:(parent["opponents"].index(j["opponent"]),j["action"]))
    ordered = [dict(index=i,**j) for i,j in enumerate(pilot+[j for j in jobs if j not in pilot])]
    files = [DESIGN,Path(__file__),LOCAL/"supply.json",*(origins.rglob("*.json"))]
    hashes = {k:v for k,v in parent["hashes"].items() if k.split("/")[0] in ("scripts","benchmarks","vendor","research")}
    hashes.update({str(f.relative_to(ROOT)):sha(f) for f in files})
    plan = {k:parent[k] for k in ("python","payload","nativePython","resources","rosterPlan","branchWallSeconds",
                                  "wallSeconds","opponents","maxSuffixPlies","runner")}
    plan.update(id=design["id"],output="results/"+design["id"],cases=cases,jobs=ordered,hashes=hashes,
        remoteHashes=remote,discovery=str(origins.relative_to(ROOT)),seedBase=SEED,repeats=2,
        design=str(DESIGN.relative_to(ROOT)),registeredAt=datetime.now(timezone.utc).isoformat())
    save(ROOT/"benchmarks/plans"/(design["id"]+".json"),plan)
    print("Registered",len(cases),"different private states and",len(ordered),"terminal games")


if __name__ == "__main__":
    with compute_slot("qualify actual private follow-up choices for paired terminal comparison"):
        register()
