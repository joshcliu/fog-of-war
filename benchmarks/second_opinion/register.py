from datetime import datetime, timezone
from pathlib import Path
import sys
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.submission_composition.study import read, save, sha

ID = "sketch5-second-opinion-2026-11-14-v1"


def register():
    source = "benchmarks/plans/sketch5-compiled-second-look-synced-2026-11-14-rc3.json"
    base = read(ROOT / source)
    groups = [
        ("king-balanced-roots-2026-11-14-rc2", ["auxiliary", "misty-opening"]),
        ("slider-rays-origins-2026-11-14-rc1", ["adaptive", "misty-resolve"]),
        ("verified-escape-roster-2026-11-14-rc2", ["auxiliary", "misty-resolve"])]
    cases = []
    for cohort, opponents in groups:
        for opponent in opponents:
            folder = ROOT / "results" / ("sketch5-" + cohort)
            family = sorted(folder.glob(f"population-{opponent}-*-white"))
            assert len(family) >= 8
            for index, white in enumerate(family[:8]):
                side = "black" if index % 2 else "white"
                game = white.with_name(white.name[:-5] + side) / "game"
                cases.append(dict(folder=str(game.relative_to(ROOT)), side=side, opponent=opponent,
                                  seed=117100001 + len(cases), replay=sha(game/"replay.json"),
                                  trace=sha(game/"candidate.jsonl")))
    assert len(cases) == 48 and not {c["folder"] for c in cases}.intersection(c["folder"] for c in base["cases"])
    pins = dict(base["hashes"])
    for path in [source, *[str(p.relative_to(ROOT)) for p in Path(__file__).resolve().parent.glob("*.py")]]:
        pins[path] = sha(ROOT / path)
    base.update(id=ID, output="results/"+ID, runner="benchmarks/second_opinion/study.py",
                registeredAt=datetime.now(timezone.utc).isoformat(), cases=cases, hashes=pins)
    base.pop("supersedes")
    base["resources"]["maximumWorkers"] = 32
    base["design"] = ("First eight distinct seeds per cohort/opponent, alternating colors; first eligible private turn. "
        "Take the second private proposal only when the two finite search-value margins sum positive and neither "
        "complete king scan loses zero-risk protection. Ties, missing evidence or deadlines preserve the primary. "
        "Searches use the same ledger and total time. No referee truth or continuation labels in policy.")
    base["gate"] = ("Complete 48 archived positions, clean execution, >=8 private disagreements and >=4 switches. "
        "If passed, play terminal continuations at every switch with both moves forced separately, common hidden "
        "position, same original clocks, identical root charge, two repeat seeds and two frozen opponents (release and "
        "Misty Resolve). Give both actions the same actors afterward. Require positive conservative paired gain and "
        "95% paired family bootstrap lower bound >0 against both before advancing to a prospective population screen. "
        "Seed 117300001+16*sourceIndex+2*repeat for suffixes. No tuning or rerolls. Record censored and failed trials.")
    save(ROOT / "benchmarks/plans" / (ID+".json"), base)

if __name__ == "__main__":
    register()
