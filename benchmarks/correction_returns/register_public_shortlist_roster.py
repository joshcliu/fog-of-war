"""Register fresh full-game source histories using the unmodified audited release runner."""
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha

ID = "sketch5-public-shortlist-origins-2026-11-14-v1"
BASE = "benchmarks/plans/sketch5-submission-composition-2026-11-13-v1.json"
DIAGNOSTIC = "results/local-search-public-shortlist-2026-11-14-v1"


def main():
    base = read(ROOT/BASE)
    supply = read(ROOT/DIAGNOSTIC/"result.json")
    parity = read(ROOT/DIAGNOSTIC/"torch-double-parity.json")
    assert supply["passed"] and parity["matchedAllModalActions"] and parity["parentsSha"] == supply["parentsSha"]
    assert all(sha(ROOT/k) == v for k,v in base["hashes"].items())
    games = []
    used = set()
    for name in ("safety","population"):
        for i,opponent in enumerate(base["opponents"]):
            for j in range(1 if name=="safety" else 12):
                seed = (2199131000 if name=="safety" else 2199132000) + 100*i + j
                used.update((seed,seed+1000000))
                for color in ("white","black"):
                    games.append(dict(id=f"{name}-{opponent}-{seed}-{color}",stage=name,opponent=opponent,seed=seed,color=color))
    assert len(games)==78 and len(used)==78
    # The protocol tree includes large archived input ledgers. Look only for our
    # new numeric seed prefix before parsing any full plan.
    seed_pattern = re.compile(rb"(?<![0-9])(?:219913[12]|220013[12])[0-9]{3}(?![0-9])")
    for path in (ROOT/"benchmarks/plans").glob("*.json"):
        collision = {int(x) for x in seed_pattern.findall(path.read_bytes())} & used
        assert not collision, (path,collision)
    result = dict(base, id=ID, output="results/"+ID, registeredAt=datetime.now(timezone.utc).isoformat(),
        games=games, purpose="Fresh authentic private histories for comparing the release move with a distinct equally risk-free-on-sample top-team model proposal. Both players in every game are frozen; these results cannot estimate a new checkpoint's strength.",
        hypothesis="The verified two-action public-model menu occurs prospectively in at least 24 seed families with moves of both colors and across three experienced enemies. A completed fresh population is the prerequisite for any paired move intervention.",
        selectionRule="Use all 72 tournament-clock games from the prospective roster and the frozen selection rule local-search-public-shortlist-2026-11-14-v1 (first eligible decision from ply 24). The six short-clock safety games are never parents. Require >=24 paired seed families, >=8 parents each color and all three opponents. Development only; no fitting or candidate promotion from this run. The reused release runner's populationThresholdPassed field describes the frozen release only and does not determine this supply gate.",
        stoppingRule="Preserve all games and any failures. Stop on integrity, clock, launch or referee errors. No rerolls, parameter changes or arena upload. A failed independent menu gate ends this proposal.",
        exclusionRule="No previously sealed 68 archived choices reused, no refitting the top-team model, no use of true boards, opponent history, outcomes or subsequent events in selecting the alternative.",
        shortlistProtocol="benchmarks/plans/local-search-public-shortlist-2026-11-14-v1.json",
        extraction="Use first eligible per frozen release seat. Assign a complete pair of colors to the same group. Lock fresh private action pairs before adjudicating their alternate returns.",
        subsequentStudy="If the prospective gate passes, use the existing private-prefix branch harness: two fixed actions, two continuation opponents and independently seeded paired repeats. Analyze terminal points per opponent and game family and include abstention. A separate protocol will fix resources, exact seeds and statistical gates before terminal labels are seen.")
    for name in (BASE, result["shortlistProtocol"], "benchmarks/correction_returns/public_shortlist.py",
                 "benchmarks/correction_returns/verify_public_shortlist.py", str(Path(__file__).relative_to(ROOT)),
                 DIAGNOSTIC+"/result.json", DIAGNOSTIC+"/torch-double-parity.json"):
        result["hashes"][name] = sha(ROOT/name)
    result["remoteHashes"]["results/sketch5-public-prior-foundation-2026-11-12-v2/current-95110001.json"] = supply["modelSha"]
    save(ROOT/"benchmarks/plans"/(ID+".json"),result)
    print(json.dumps(dict(id=ID, games=len(games), workers=result["resources"]["maximumWorkers"], freshSeedFamilies=len(used)//2)))


if __name__=="__main__":
    with compute_slot("register fresh private two-action source histories"):
        main()
