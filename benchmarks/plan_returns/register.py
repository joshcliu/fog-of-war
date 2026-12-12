"""Seal opening-disjoint native histories, counterfactual assignments, and the learning rule."""
from collections import defaultdict
from datetime import datetime, timezone
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import chess
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.full_menu_search.rollout_player import load_actor
from benchmarks.plan_returns.selector import features
from benchmarks.submission_composition.study import read, save, sha
from research.full_menu_player import Player
from research.four_turn_private_policy import FourTurnPolicy
from research.search_supported_plans import propose

NAME = "plan-execution-returns-2026-11-16-v1"


def register():
    prior = read(ROOT/"benchmarks/plans/sketch5-elite-action-returns-2026-11-16-v1.json")
    p = {k:prior[k] for k in ("python","nativePython","rosterPlan","payload","branchWallSeconds",
                               "maxSuffixPlies","resources","opponents")}
    p.update(id="sketch5-"+NAME, output="results/sketch5-"+NAME, discovery="results/local-"+NAME+"/origins",
             encoder="results/local-full-menu-search-fit-2026-11-16-v1/player.json",
             experts="results/local-four-turn-private-policy-2026-11-16-v1/persistent.json",
             status="registered", registeredAt=datetime.now(timezone.utc).isoformat(),
             runner="benchmarks/plan_returns/study.py", timeControl="180+2",
             treatment="Fix the first move. During the next four own turns, a selected behavioral expert ranks at most three top native-Q alternatives plus native. Require full independent risk-sample support, danger no worse than native, and Q within .20 signed units. Preserve changed guards, royal captures and the deadline. All subsequent moves come from frozen native search.",
             selection="96 training openings, each assigned three of eight options plus exact native. Fit a ridge selector to within-opening terminal point differences from native. Five private features per expert, intercept penalty 12, other coefficients 24. Select argmax predicted positive advantage or use native. No hyperparameter sweep.",
             validation="Reserve up to 24 unique validation openings (minimum 16), both defenders. Cross native/chosen first move with native/selected four-turn follow-up. Share branch outcomes for identical interventions. Gates require a positive paired opening-family 95% lower bound for the full plan vs native and positive mean follow-through at the native first move against both defenders. No direct promotion. Report opportunity and intervention counts including abstentions and all errors.",
             stopping="Stop at any failure, missing result, nonzero engine exit, invalid history, clock, illegal move, or censorship. If the fit has zero executed alternatives, archive as a failed intervention. Test families sealed. After passing, independently test whole games and a held-out third defender.",
             resourcesNote="Independent pinned 2-core/4-thread lanes, memory-based count up to 32. Native CPU search, inference and ridge on CPU. Per-game 8GiB RSS watchdog and elapsed limit. Managed source/compute locks, default remote worker 8GiB per-process virtual memory cap.")
    corpus = ROOT/"results/sketch5-private-teacher-2026-11-14-v2"
    groups = defaultdict(list)
    for r in sorted(corpus.glob("game-*/result.json")):
        spec = read(r)["spec"]
        opening = tuple(read(r.parent/"referee.json")["moves"][:8])
        groups[opening].append((r.parent, spec["split"]))
    encoder = Player(ROOT/p["encoder"])
    experts = FourTurnPolicy(ROOT/p["experts"])
    base = ROOT/p["discovery"]
    cases = {}
    jobs = []
    remote = {k:v for k,v in prior["remoteHashes"].items() if k.endswith("manifest.json")}
    for split, limit in (("train",96), ("validation",24)):
        families = [group for group in groups.values() if {s for _,s in group} == {split}]
        rng = random.Random(168011 if split=="train" else 168012)
        rng.shuffle(families)
        options = list(range(8))
        rng.shuffle(options)
        n = 0
        for group in families:
            if n == limit:
                break
            directory = group[0][0]
            provenance = read(directory/"result.json")
            replay = read(directory/"referee.json")
            sides = ["white","black"]
            if n % 2:
                sides.reverse()
            chosen = None
            for side in sides:
                filename = side+"-private.json"
                assert sha(directory/filename) == provenance["files"][filename]
                private = read(directory/filename)
                eligible = sorted(int(k) for k,d in private["decisions"].items()
                                  if 8 <= int(k) <= 48 and d["teacher"] and d["targetEligible"]
                                  and d["source"] == "search" and len(d["legal"])>=3)
                if not eligible:
                    continue
                target = (12,24,38)[(n//2)%3]
                ply = min(eligible,key=lambda k:(abs(k-target),k))
                source = directory/side/"private-rpc.jsonl"
                for line in source.open():
                    packet = json.loads(line)
                    row = packet["value"].get("row") if packet["direction"]=="output" else None
                    if row and row["ply"]==ply:
                        chosen = side,ply,row
                        break
                assert chosen
                break
            if not chosen:
                continue
            side,ply,row = chosen
            index = len(cases)
            case_id = directory.name
            frames = replay["frames"]
            def charge(j):
                return frames[j]["clocks"][j%2]+2-frames[j+1]["clocks"][j%2]
            prefix = [dict(move=replay["moves"][j],elapsed=charge(j)) for j in range(ply)]
            compact = {}
            folder = base/case_id
            save(folder/"prefix.json",prefix)
            for k,s in enumerate(("white","black")):
                src = directory/(s+"-private.json")
                assert sha(src)==provenance["files"][src.name]
                old = read(src)
                compact[s] = dict(side=s,observations=old["observations"][:ply+1],
                                  ownMoves={j:v for j,v in old["ownMoves"].items() if int(j)<ply},
                                  clock=frames[ply]["clocks"][k])
                save(folder/src.name, compact[s])
            h = load_actor(side=="white",compact[side])
            moves = sorted(h.tracker.legal_moves(),key=lambda m:m.uci())
            decision = private["decisions"][str(ply)]
            assert row["move"]==replay["moves"][ply]==decision["move"]
            assert sorted(decision["legal"])==[m.uci() for m in moves]
            opts = [propose(row,h,moves,encoder,experts,o)[0] for o in range(8)]
            case = dict(index=index,id=case_id,split=split,side=side,ply=ply,rootSeconds=charge(ply),
                        native=row["move"],rootByOption=opts,actions=sorted(set(opts+[row["move"]])),
                        opening=replay["moves"][:8],features=features(h,encoder,experts))
            position(p,case)
            cases[str(index)] = case
            for f in [directory/"result.json",directory/"referee.json",source]:
                remote[str(f.relative_to(ROOT))]=sha(f)
            if split=="train":
                options_assigned = [options[(3*n+j)%8] for j in range(3)]
                for option in [-1]+options_assigned:
                    jobs.append(dict(index=len(jobs),parent=index,option=option,action=case["actions"].index(case["native"]),
                                     opponent=p["opponents"][(n//2+n%2)%2],seed=168010100+4*index))
            n += 1
        assert n == 96 if split=="train" else n>=16
    assert len({tuple(c["opening"]) for c in cases.values()})==len(cases)
    files = [k for k in prior["hashes"] if k.startswith("benchmarks/") and "/plans/" not in k and "register_" not in k]
    files += [p["encoder"],p["experts"],p["rosterPlan"],"scripts/remote_worker.py","scripts/remote_compute.py",
              "research/full_menu_player.py","research/private_attack_map.py","research/four_turn_private_policy.py",
              "research/private_action_returns.py","research/search_supported_plans.py","vendor/mit-starter/referee.py",
              "vendor/mit-starter/uniform_random.py","benchmarks/belief_value/data.py","benchmarks/full_menu_search/rollout_player.py"]
    files += [str(f.relative_to(ROOT)) for f in (ROOT/"benchmarks/plan_returns").glob("*.py")]
    files += [str(f.relative_to(ROOT)) for f in base.rglob("*.json")]
    p.update(cases=cases,trainJobs=jobs,hashes={f:sha(ROOT/f) for f in sorted(set(files))},remoteHashes=remote)
    save(ROOT/"benchmarks/plans"/(p["id"]+".json"),p)
    print(p["id"],len(cases),len(jobs),flush=True)


if __name__ == "__main__":
    with compute_slot("register native four-turn interventions"):
        register()
