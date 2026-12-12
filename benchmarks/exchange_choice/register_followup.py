"""Freeze a private four-ply rollout comparison before extracting labels."""
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.submission_composition.study import read, save, sha

ID = "sketch5-private-followup-rollout-2026-11-18-v1"
MODEL = "results/local-full-menu-search-fit-2026-11-16-v1/player.json"
SOURCES = {"exchange": ("exchange-choice-2026-11-18", "opponent"),
           "fullmenu": ("full-menu-release-2026-11-17", "candidate")}


def register():
    path = ROOT/"benchmarks/plans"/(ID+".json")
    assert not path.exists() and not (ROOT/"results"/ID).exists()
    scripts = ["benchmarks/exchange_choice/"+n+".py" for n in (
        "followup_rollout", "register_followup", "terminal_rules_audit", "learned_choice")]
    scripts += ["benchmarks/compute_slot.py", "benchmarks/continuation_value/study_v3.py",
                "benchmarks/submission_composition/study.py", "research/full_menu_player.py",
                "vendor/mit-starter/referee.py", "vendor/mit-starter/uniform_random.py", MODEL]
    remote = {}
    cases = []
    families, openings = set(), set()
    for name,(source,actor) in SOURCES.items():
        origin = "benchmarks/plans/sketch5-"+source+"-v1.json"
        scripts.append(origin)
        plan = read(ROOT/origin)
        for c in plan["cases"].values():
            trace = c["sourceFolder"]+"/"+actor+".jsonl"
            remote[trace] = sha(ROOT/trace)
            families.add(c["originSeed"])
            openings.add(c["opening"])
            cases.append(dict(id=f"{name}-{c['index']}", group=name, trace=trace, seed=c["originSeed"],
                              opening=c["opening"], ply=c["ply"], actions=c["actions"]))
    excluded = []
    family_games = {}
    for game in sorted((ROOT/"results/sketch5-wide-refine-confirm-2026-11-17-v1/wide").glob("population-*/game")):
        spec = read(game/"spec.json")
        frames = read(game/"replay.json")["frames"]
        opening = " ".join(r["move"] for r in frames[1:9])
        family_games.setdefault(spec["seed"], []).append((game, opening))
    for seed, games in family_games.items():
        assert len(games) == 2
        if seed in families or any(opening in openings for _,opening in games):
            excluded.append(seed)
            continue
        for game, opening in games:
            trace = str((game/"opponent.jsonl").relative_to(ROOT))
            remote[trace] = sha(ROOT/trace)
            replay = str((game/"replay.json").relative_to(ROOT))
            remote[replay] = sha(ROOT/replay)
            cases.append(dict(id=game.parent.name, group="forecast", seed=seed, trace=trace, opening=opening, replay=replay))
    assert sum(c["group"] == "forecast" for c in cases) >= 40
    plan = dict(id=ID, output="results/"+ID, model=MODEL, python=".venv-attacker-v1/bin/python",
                workers=24, resources=dict(maximumWorkers=12), cases=cases, excludedForecastSeeds=sorted(excluded),
                method=dict(seed=168818303, draws=4, seconds=.4, margin=.03),
                protocol=[
                    "Development on previously inspected 32 exchange and 10 full-menu origins. Each first action has two paired seeds per defender. Use the original actor's private search draws. Scores from the failed exchange cohort are descriptive only.",
                    "At both horizons use the identical four stratified reply quantiles. Each later ply has its own independently shuffled strata, shared across actions and sampled worlds. Both seats draw from the same frozen policy on their simulated private menus. Use exact course terminal points or the mean of the two private signed values in focal points. No prior repetition counts in root FENs.",
                    "After each complete draw across ALL worlds and both actions retain the scores. Compare each horizon at the same 400ms additional time allowance and >0.03 estimated advantage. Keep native for zero complete draws. Report full four-draw comparisons separately. Elapsed receipts simulate an interruptible boundary and exclude process and model startup; the live adapter is outside this test.",
                    "Transfer forecast panel: take one hash-selected searched ply 16-64 of frozen v5 per game of the 100-game wide confirmation after removing both colors of any seed sharing a development family or eight-ply opening. Seal probabilities before inspecting later moves. Predict an actual capture on our next turn other than immediately recapturing an enemy piece that just captured. A game ending before then is a zero. Include quiet first moves, untouched initial beliefs and both colors. Report complete forecasts and Brier versus leave-one-seed-out event prevalence, clustered by seed.",
                    "A new playing study requires at least four timely four-ply switches, nonnegative descriptive gain over both two-ply and native for each development defender cell, pooled opening-paired 95% lower bounds above zero against both controls, and positive 95% lower bound for transfer Brier improvement. Record all missing histories, deadline misses and failures. No new games, score eligibility or deployment from this diagnostic."
                ], hashes={k:sha(ROOT/k) for k in scripts}, remoteHashes=remote)
    save(path, plan)
    print({name:sum(c["group"]==name for c in cases) for name in ("exchange","fullmenu","forecast")})


if __name__ == "__main__":
    register()
