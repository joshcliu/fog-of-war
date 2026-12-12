"""Find every archived decision where the intended move changed during a paid extension."""
import gzip
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PARENT = ROOT/"results/sketch5-v7-earned-search-400-2026-11-23-v1"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def cases_from_logs(first_seed):
    cases = []
    pins = {}
    folders = sorted((PARENT/"match").glob("*-directed-*"))
    assert len(folders) == 100
    for d in folders:
        spec = read(d/"spec.json")
        side = spec["color"]
        focal = d/(side+".jsonl.gz")
        pins[str(focal.relative_to(ROOT))] = digest(focal)
        with gzip.open(focal) as f:
            changed = [t for t in map(json.loads, f) if t["decisionSource"] == "search"
                       and t.get("earnedExtended") and t["earnedIntended"] != t["move"]]
        if not changed:
            continue
        for name in ("spec.json","white.jsonl.gz","black.jsonl.gz","replay.json.gz","receipt.json"):
            p = d/name
            pins[str(p.relative_to(ROOT))] = digest(p)
        with gzip.open(d/"replay.json.gz") as f:
            frames = json.load(f)["frames"]
        assert [fr["move"] for fr in frames[1:5]] == spec["opening"]
        for t in changed:
            ply = 2*(t["decision"]-1)+int(side=="black")
            assert frames[ply+1]["move"] == t["move"]
            base = first_seed+32*len(cases)
            cases.append(dict(id=spec["id"],side=side,ply=ply,native=t["earnedIntended"],expert=t["move"],
                openingSeed=spec["seed"],seatSeeds=[spec["whiteSeed"],spec["blackSeed"]],
                compared=t["earnedAlternative"],postDecisionClocks=frames[ply+1]["clocks"],
                futureSeeds=[base+8*i for i in range(4)]))
    assert len(cases)==26 and len({(c["id"],c["ply"]) for c in cases})==26
    assert len({c["id"] for c in cases})==21 and len({c["openingSeed"] for c in cases})==17
    return cases,pins
