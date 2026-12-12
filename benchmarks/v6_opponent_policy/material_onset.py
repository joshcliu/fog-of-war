"""Locate sustained material losses and check which search machinery was active."""

from collections import defaultdict
import gzip
import json
from pathlib import Path
from statistics import median
import sys

from benchmarks.v6_common_action.material_review import game_case


def review(study):
    groups = defaultdict(list)
    games = []
    for directory in sorted((study / "match").iterdir()):
        if not directory.is_dir():
            continue
        game = game_case(directory)
        swing = game["firstSustained"]
        if swing and swing["privateTurnAvailable"]:
            # The player's move immediately precedes the opponent's capture.
            turn = swing["ply"] // 2
            with gzip.open(directory / (game["side"] + ".jsonl.gz"), "rt") as stream:
                decision = next((row for row in map(json.loads, stream)
                                 if row["decision"] == turn), None)
            if decision:
                assert decision["move"] == swing["own"]
                swing.update(freshRoots=decision.get("freshWorlds"),
                             tacticalSwaps=decision.get("tacticalSwaps"),
                             forecastBindings=decision.get("opponentPolicyBindings"))
        games.append(game)
        groups[game["arm"], game["points"]].append(game)
    assert len(games) == len({g["id"] for g in games}) == 100

    panels = {}
    for (arm, points), rows in sorted(groups.items()):
        swings = [g["firstSustained"] for g in rows if g["firstSustained"]]
        turns = [s for s in swings if s["privateTurnAvailable"]]
        panels.setdefault(arm, {})[str(points)] = dict(
            games=len(rows), sustainedDeficit=len(swings),
            medianOnsetPly=median(s["ply"] for s in swings) if swings else None,
            afterPlyEight=sum(s["ply"] > 8 for s in swings),
            privateTurns=len(turns),
            searched=sum(s["source"] == "search" for s in turns),
            noFreshRoots=sum(s.get("freshRoots") == 0 for s in turns),
            swaps=sum(bool(s.get("tacticalSwaps")) for s in turns),
            hiddenCapturer=sum(bool(s["captured"]) and not s["opponentSourceVisible"] for s in turns),
            movedVictim=sum(bool(s["movedVictim"]) for s in turns),
        )
    return dict(definition="At least three material points behind for six consecutive plies. Retrospective.",
                panels=panels, games=games)


if __name__ == "__main__":
    directory = Path(sys.argv[1])
    result = review(directory)
    with (directory / "material-onset-review.json").open("x") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    print(json.dumps(result["panels"], indent=2))
