"""Count supervised placement labels and duplicate private prefixes in six development cohorts."""
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
COHORTS = ("entry-chance", "common-action", "king-horizon", "opponent-response",
           "opportunity-spread", "survival-exchange")


def inventory():
    labels = defaultdict(Counter)
    openings = Counter()
    sources = {}
    for cohort in COHORTS:
        matches = ROOT / f"results/sketch5-v6-{cohort}-2026-11-21-v1/match"
        paths = sorted(matches.glob("control-*/replay.json.gz"))
        assert len(paths) == 50
        for path in paths:
            raw = path.read_bytes()
            sources[str(path.relative_to(ROOT))] = hashlib.sha256(raw).hexdigest()
            frames = json.loads(gzip.decompress(raw))["frames"]
            openings[tuple(f["move"] for f in frames[1:9])] += 1
            prefixes = {side: hashlib.sha256(side.encode()) for side in ("white", "black")}
            previous = None
            for ply, frame in enumerate(frames[:-1]):
                side = "black" if ply % 2 else "white"
                if previous is not None:
                    prefixes[previous].update(frame["move"].encode() + b"/")
                for name, prefix in prefixes.items():
                    prefix.update(frame[name].encode())
                view, board = frame[side], frame["board"]
                assert len(view) == len(board) == 64
                assert all(v == "?" or v == piece for v, piece in zip(view, board))
                hidden = "".join(piece if v == "?" else "." for v, piece in zip(view, board))
                labels[prefixes[side].digest()][hidden] += 1
                previous = side
    ambiguous = [sum(counts.values()) for counts in labels.values() if len(counts) > 1]
    return dict(games=len(sources), decisions=sum(sum(c.values()) for c in labels.values()),
                distinctPrivateHistories=len(labels), firstEightPlyFamilies=len(openings),
                mostCommonOpeningGames=max(openings.values()),
                historiesWithDifferentHiddenPlacements=len(ambiguous),
                decisionsWithThoseHistories=sum(ambiguous), replaySha256=sources)


if __name__ == "__main__":
    destination = ROOT / "results/local-v6-placement-data-inventory-2026-11-21-v1.json"
    result = inventory()
    with destination.open("x") as stream:
        json.dump(result, stream, indent=2)
        stream.write("\n")
    print(json.dumps({k: v for k, v in result.items() if k != "replaySha256"}))
