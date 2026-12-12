"""Seal eight-move census, timing control, opponent, resources, and fresh seed blocks."""
import json
from pathlib import Path
from benchmarks.v7_fresh_grid import register as starts
from benchmarks.v8_opening_census.build import HERE, ROOT, wide

JOB="sketch5-v8-uncapped-opening-eight-2026-11-26-v1"
PREVIOUS="sketch5-v8-opening-reply-carry-2026-11-26-v3"

def register():
    parent=starts.PLANS/(PREVIOUS+".json")
    p=json.loads(parent.read_bytes())
    del p["amendment"]
    source=Path("results")/PREVIOUS/"sources"
    build=json.loads((ROOT/source.parent/"build.json").read_bytes())
    for name,sha in build["sources"].items():
        p["remoteHashes"][str(source/name)]=sha
    for f in [parent,*sorted(HERE.glob("*.py")),HERE/"private.json",HERE/"census.inc"]:
        p["hashes"][str(f.relative_to(ROOT))]=wide.grid.engine.digest(f)
    lines=[]
    seed=942830017
    while len(lines)<50:
        for line in starts.fresh_openings(seed):
            if line not in lines and len(lines)<50:lines.append(line)
        seed+=1
    p.update(id=JOB,output="results/"+JOB,runner=str((HERE/"study.py").relative_to(ROOT)),censusSources=str(source),
        firstSeed=942610001,openingSeed=942830017,probeSeed=942720019,bootstrapSeed=942720021,
        openings=[o for line in lines for o in ([],line)],
        hypothesis="Searching each currently compatible retained board during the opening can prepare more of the replies actually encountered and improve terminal points.",
        design="200 games per arm against frozen submitted v7. Each of 50 natural and 50 fresh four-ply seed blocks is played in both colors with the same per-seat seeds. Run census fixtures first, then the matched time controls in separately shuffled parallel batches. Measure actual time mismatches and note possible between-batch host load.",
        timing="180+2. Census and construction on own moves 1 through 8 inclusive have no study-imposed time limit or 40-second bank threshold. Following construction, allow four additional seconds of strategy/reply work inside the existing hard game deadline and reserve. Forced prefix moves follow the usual forced-move path and count toward eight. On own turn nine onward both use the ordinary 256-root joint search (up to two seconds after construction). Existing supervisor standby and bank deadlines stay active.",
        method="Census targets each distinct board in the current retained belief. Preserve all matching carried histories; shuffle missing distinct boards, expand the legal actions at each root with unit fresh mass, preserve collected roots on memory pressure. Keep the existing belief storage and compression rules. The census bypasses the learned 512-candidate sampler only on these opening decisions. Existing follow-up preparation may use 0.60 seconds on up to 64 parent paths. A root expansion does not imply deep search of every continuation.",
        control="Ordinary 256-root policy uses the paired challenger's referee charge for that numbered opening turn as its total target. Deduct its own belief time. Only eight nonnegative time values cross the comparison. If the challenger never reached the corresponding turn use four seconds, label unmatched. If either bot cannot use the target, keep the game and report actual mismatch. Standby, clock and memory failures count.",
        measurement="Archive both private traces and replay, target and completed distinct boards, >512 turns, construction elapsed, remaining usable clock at completion, iterations, emergency moves, time/memory stops and real charged time. On the following turn through own turn nine compare the actual private observation and retrospectively the actual reply with pre-existing searched paths. Count missing returns as misses. Stratified paired bootstrap by two-color seed block, scores by color/start, and forfeits.",
        preflight="Verify inherited inputs, frozen executable and default-off parity in both seats. Replay fixed private histories with own moves only, exercising Black move 8 at 1097 retained boards, White move 8 at 32096 and White move 9 at 1264. Check an ordinary 256-root control granted seven seconds. Eighth-turn census must exceed 512 and cover the entire support; ninth must use ordinary refill. Verify clock controls, fixture join, isolation and UCI readiness.",
        gate="Nominate for fresh replication only after 400 games, at least 120/200 for census vs v7, positive paired lower 95% bound vs matched 256, observed widening/preparation and higher prepared-view rate, zero forfeits and no missing return telemetry. Report actual timing mismatch before interpreting the comparison.")
    with (starts.PLANS/(JOB+".json")).open("x") as f:
        json.dump(p,f,indent=2);f.write("\n")

if __name__=="__main__":register()
