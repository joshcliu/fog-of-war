"""Verify the public archive and measure repeated complete games across the model split."""
from collections import Counter, defaultdict
from datetime import datetime
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.greek_gift_model.collect_month import OUT, SIDES, read, save


def audit():
    manifest = read(OUT / "manifest.json")
    selection = read(OUT / "selection.json")
    snapshot = read(OUT / "snapshot.json")
    meta = {g["id"]: g for g in selection}
    ranked = {entry["id"] for entry in snapshot["ranked"]}
    entries = manifest["games"]
    assert len(selection) == len(meta) == len(entries)
    assert {entry["id"] for entry in entries} == meta.keys()
    assert set(manifest["top30Ids"]) == ranked and len(ranked) == 30
    assert (manifest["start"], manifest["end"]) == (snapshot["start"], snapshot["end"])
    start, end = map(datetime.fromisoformat, (manifest["start"], manifest["end"]))
    opponents = Counter()
    controls = Counter()
    rules = Counter()
    colors = Counter()
    versions = Counter()
    trajectories = defaultdict(Counter)
    private_trajectories = defaultdict(Counter)
    by_team = defaultdict(Counter)
    fields = ("id", "result", "reason", "whitePlayerId", "blackPlayerId", "whiteVersion", "blackVersion")
    for entry in entries:
        path = (ROOT / entry["path"]).resolve()
        assert path.is_relative_to(ROOT) and path.stem == entry["id"]
        raw = path.read_bytes()
        assert sha256(raw).hexdigest() == entry["sha256"]
        game = json.loads(raw)
        listed = meta[entry["id"]]
        assert all(game[k] == listed[k] for k in fields)
        assert start <= datetime.fromisoformat(listed["createdAt"].replace("Z", "+00:00")) <= end
        side, other = SIDES if game["whitePlayerId"] == snapshot["team"] else SIDES[::-1]
        assert game[side + "PlayerId"] == snapshot["team"] and game[other + "PlayerId"] in ranked - {snapshot["team"]}
        version = game[side + "Version"]
        versions[version] += 1
        opponents[game[other]] += 1
        colors[side] += 1
        rules[game["rulesVersion"]] += 1
        controls[json.dumps(game["timeControl"], sort_keys=True)] += 1
        frames = game["frames"]
        assert len(frames) == listed["plies"] + 1
        assert all(f["ply"] == i and all(len(f[k]) == 64 for k in (*SIDES, "board")) for i, f in enumerate(frames))
        if version == 33:
            continue
        phase = "development" if version == 30 else "training"
        assert version in (25, 27, 28, 29, 30)
        public = sha256(side.encode())
        private = sha256(side.encode())
        for i, frame in enumerate(frames[1:], 1):
            move = frame["move"].encode()
            public.update(move + b" ")
            private.update(frames[i-1][side].encode())
            if (i % 2 == 1) == (side == "white"):
                private.update(move + b" ")
        private.update(frames[-1][side].encode())
        trajectories[phase][public.hexdigest()] += 1
        private_trajectories[phase][private.hexdigest()] += 1
        if phase == "training":
            by_team[game[other]][side] += 1
            loss = game["result"] == ("0-1" if side == "white" else "1-0")
            by_team[game[other]][side + "Losses"] += int(loss)

    def overlap(counts):
        train, dev = counts["training"], counts["development"]
        return dict(uniqueTraining=len(train), uniqueDevelopment=len(dev),
                    developmentGames=sum(dev.values()),
                    developmentGamesSeenExactlyInTraining=sum(n for key, n in dev.items() if key in train))

    result = dict(games=len(entries), colors=colors, opponents=opponents, versions=versions,
                  rules=rules, timeControls=controls, trainingByOpponent=by_team,
                  completeMoveSequences=overlap(trajectories),
                  completeGreekPrivateViewAndOwnMoves=overlap(private_trajectories),
                  signatureDefinition="Same color, every move or every private board view and prior own move. Clock differences are ignored. No v33 behavioral signatures computed.",
                  manifestSha256=sha256((OUT / "manifest.json").read_bytes()).hexdigest())
    save(OUT / "corpus-audit.json", result)
    print(result["games"], result["completeMoveSequences"], result["completeGreekPrivateViewAndOwnMoves"])


if __name__ == "__main__":
    audit()
