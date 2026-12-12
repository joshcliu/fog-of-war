"""Join the published slow-update census to the acting seat's adjacent private views."""
from collections import Counter
import gzip
import json
from pathlib import Path
from statistics import median

from benchmarks.v7_belief_tail.census import FIELDS, ROOT


def survey():
    counts = {group: Counter() for group in ("slow", "ordinary")}
    seconds = {group: Counter() for group in counts}
    slow_streaks = []
    episodes = []
    for field in FIELDS:
        for directory in sorted((ROOT / "results" / field / "match").glob("*-ordinary-*")):
            seat = json.loads((directory / "spec.json").read_bytes())["color"]
            with gzip.open(directory / "replay.json.gz") as stream:
                views = [frame[seat] for frame in json.load(stream)["frames"]]
            with gzip.open(directory / (seat + ".jsonl.gz")) as stream:
                turns = list(map(json.loads, stream))
            streak = 0
            episode = None
            for index, turn in enumerate(turns):
                assert turn["decision"] == index + 1
                ply = 2 * index + int(seat == "black")
                if ply == 0:
                    continue
                old, new = views[ply-1:ply+1]
                streak = streak + 1 if old == new else 0
                elapsed = turn.get("beliefSeconds")
                if turn["decisionSource"] != "prefix" and elapsed is not None:
                    group = "slow" if elapsed > 10 else "ordinary"
                    label = "same" if streak else "different"
                    counts[group][label] += 1
                    seconds[group][label] += elapsed
                    if group == "slow":
                        slow_streaks.append(streak)
                        if streak and episode is None:
                            episode = dict(field=field, game=directory.name, firstSlowTurn=index+1)
                            episodes.append(episode)
                if episode is not None and not streak:
                    episode["firstChangedTurn"] = index + 1
                    previous = turns[index-1]
                    if all(t["decisionSource"] == "search" and t.get("positions", 0) > 0 and
                           t.get("approximateBelief") is False for t in (previous, turn)):
                        episode["exactPreviousPool"] = previous["positions"]
                        episode["exactCurrentPool"] = turn["positions"]
                    episode = None
    assert sum(counts["slow"].values()) == 91 and sum(counts["ordinary"].values()) == 6638
    ratios = [ep["exactCurrentPool"]/ep["exactPreviousPool"] for ep in episodes if "exactCurrentPool" in ep]
    return dict(counts=counts, seconds=seconds, slowInvisibleStreaks=Counter(slow_streaks), episodes=episodes,
                exactCompletedEpisodes=len(ratios), medianPoolRatio=median(ratios),
                contractedOverTenfold=sum(x < 0.1 for x in ratios))


if __name__ == "__main__":
    print(json.dumps(survey(), indent=2))
