"""Select frequently reached private histories without reading game outcomes."""
from hashlib import sha256
import json
from pathlib import Path

from benchmarks.greek_gift_model.opening_book import OpeningBook

ROOT = Path(__file__).resolve().parents[2]
BOOK = ROOT / "results/local-v7-greek-connected-book-2026-11-22-v1/book.json"
ARCHIVE = ROOT / "data/public-top30-greek-gift-month-2026-11-21-v1/manifest.json"
FIXTURES = Path(__file__).with_name("prepared_position_inputs.json")


def extract():
    entries = json.loads(BOOK.read_bytes())
    files = {r["id"]: r for r in json.loads(ARCHIVE.read_bytes())["games"]}
    groups = {}
    for key, node in entries.items():
        if node["turn"] not in (3, 4, 5):
            continue
        actions = []
        parent = node["parent"]
        while parent:
            parent_key, action = parent
            actions.insert(0, action)
            parent = entries[parent_key]["parent"]
        if node["side"] == "white":
            if actions[:2] != ["d2d4", "c1f4"]:
                continue
            group = "d4-Bf4"
        elif actions[0] in ("c7c6", "g8f6"):
            group = actions[0]
        else:
            continue
        groups.setdefault((group, node["turn"]), []).append((-node["observations"], key))
    rows = []
    for (group, turn), candidates in sorted(groups.items()):
        for _, key in sorted(candidates)[:2]:
            node = entries[key]
            record = files[node["example"]]
            raw = (ROOT / record["path"]).read_bytes()
            assert sha256(raw).hexdigest() == record["sha256"]
            game = json.loads(raw)
            side = node["side"]
            assert game[side] == "Greek Gift" and game[side+"Version"] in (25, 27, 28, 29)
            digest = OpeningBook({}, side, 0)
            steps = []
            for i in range(turn):
                ply = int(side == "black") + 2*i
                views = [frame[side] for frame in game["frames"][max(0, ply-1):ply+1]]
                seen = digest.observe(views)
                step = {"views": views}
                if i+1 < turn:
                    step["own"] = game["frames"][ply+1]["move"]
                    digest.commit(step["own"])
                steps.append(step)
            assert seen == key
            rows.append(dict(key=key, side=side, group=group, turn=turn, steps=steps,
                             support=node["observations"]))
    assert len(rows) == 18 and len({r["key"] for r in rows}) == 18
    return rows


if __name__ == "__main__":
    FIXTURES.write_text(json.dumps(extract(), indent=2)+"\n")
