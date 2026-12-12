"""Ask an independent field policy for a move when v7's choice looks dangerous."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import random
from statistics import mean

from benchmarks.greek_gift_model.fit_move_risk import np, probability
from benchmarks.greek_gift_model.move_risk import choices
from benchmarks.greek_gift_model.prepare_defense import INPUT, LABELS, hash_file, prepare_game
from benchmarks.greek_gift_model.qualify_opening import DATA, OUT, ROOT, compute_slot, read, save
from benchmarks.public_policy.private_stream import export_actor
from benchmarks.public_prior.inference import Prior

DESIGN = Path(__file__).with_name("field_escape_protocol.json")
PRIOR = ROOT / "results/sketch5-public-prior-foundation-2026-11-12-v2"
PUBLIC = ROOT / "results/sketch5-v7-greek-private-defense-2026-11-22-v1"
NATURAL = ROOT / "results/sketch5-v7-responsive-refinement-2026-11-22-v1"
DEST = ROOT / "results/local-v7-field-escape-2026-11-22-v1"


class FieldEscape:
    def __init__(self):
        weights = read(OUT / "private-defense-model.json")
        assert weights["qualified"] and weights["codeHashes"]["move_risk.py"] == hash_file(DESIGN.with_name("move_risk.py"))
        self.coef = np.asarray(weights["coef"])
        self.nets = []
        self.hashes = [hash_file(OUT / "private-defense-model.json")]
        for report in read(PRIOR / "conversion.json")["reports"]:
            path = PRIOR / f"current-{report['seed']}.json"
            assert report["passed"] and hash_file(path) == report["convertedSha256"]
            self.nets.append(Prior(path))
            self.hashes.append(hash_file(path))
        assert len(self.nets) == 2

    def propose(self, features, native, source):
        legal = features["legal"]
        assert native in legal
        if source != "search" or len(legal) < 2:
            return native, "no-search-or-choice"
        king = "k" if features["side"] == "white" else "K"
        def destination(move):
            return ord(move[2]) - ord("a") + 8 * (int(move[3]) - 1)
        if any(features["view"][destination(m)] == king for m in legal):
            return native, "king-capture"
        risks = dict(zip(legal, probability(np.asarray(choices(features)), self.coef), strict=True))
        if risks[native] < .25:
            return native, "low-risk"
        p, q = [net(features) for net in self.nets]
        scores = {m: (p[m] + q[m]) / 2 for m in legal}
        best, second = sorted(legal, key=scores.get, reverse=True)[:2]
        if scores[best] == scores[second] or scores[best] < 2 * scores[native]:
            return native, "expert-uncertain"
        if risks[best] > risks[native] - .15:
            return native, "insufficient-risk-reduction"
        return best, "switch"


def natural_roster():
    roster = [r for r in read(NATURAL / "match-roster.json") if r["arm"] == "off"]
    assert len(roster) == 100
    return {r["id"]: r for r in roster}


def sources(panel):
    if panel == "public":
        plan = read(PUBLIC / "protocol.json")
        assert hash_file(INPUT) == plan["hashes"][plan["wire"]]
        for gid, wire in read(INPUT).items():
            folder = PUBLIC / "histories" / gid
            native = [json.loads(line) for line in (folder / "native.jsonl").read_text().splitlines()]
            game = read(DATA / "replays" / (gid + ".json"))
            yield gid, wire["side"], "Greek Gift", game, native
    else:
        for gid, spec in natural_roster().items():
            folder = NATURAL / "match" / gid
            if not (folder / "score.json").is_file():
                continue
            side = spec["color"]
            receipt = read(folder / "receipt.json")
            assert receipt["clock"] == [180, 2] and spec == read(folder / "spec.json")
            cmd = receipt["commands"][int(side == "black")]
            assert "FOW_TACTICAL32=tactical" in cmd
            with gzip.open(folder / "replay.json.gz", "rt") as stream:
                game = json.load(stream)
            with gzip.open(folder / (side + ".jsonl.gz"), "rt") as stream:
                native = [json.loads(line) for line in stream]
            yield gid, side, spec["opponent"], game, native


def seal(panel, policy):
    games = {}
    for gid, side, opponent, game, native in sources(panel):
        rows = export_actor(game, side)
        assert len(rows) - 1 <= len(native) <= len(rows) + 1
        decisions = {}
        for index, row in enumerate(rows):
            f = row["features"]
            if not f["ply"] or f["view"] != f["previousView"]:
                continue
            d = {"observed": row["target"]}
            if index < len(native):
                n = native[index]
                assert n["decision"] == index + 1 and abs(n["bank"] - f["clock"]) < .0002
                if panel == "natural":
                    assert n["move"] == row["target"]
                move, reason = policy.propose(f, n["move"], n["decisionSource"])
                d.update(native=n["move"], proposal=move, reason=reason, nativeMass=n.get("strategy", {}).get(move, 0))
            decisions[f["ply"]] = d
        games[gid] = dict(side=side, opponent=opponent, decisions=decisions)
    missing = sorted(set(natural_roster()) - set(games)) if panel == "natural" else []
    assert len(games) == (98 if panel == "natural" else 80)
    save(DEST / (panel + "-decisions.json"), dict(games=games, omitted=missing,
         design=hash_file(DESIGN), models=policy.hashes, selector=hash_file(Path(__file__))))


def score(panel):
    path = DEST / (panel + "-decisions.json")
    sealed = read(path)
    if panel == "public":
        assert hash_file(LABELS) == read(PUBLIC / "protocol.json")["truthHash"]
        public_truth = read(LABELS)
    counts = Counter()
    by_game = []
    examples = []
    strata = defaultdict(list)
    for gid, side, opponent, game, _ in sources(panel):
        decisions = sealed["games"][gid]["decisions"]
        labels = public_truth[gid] if panel == "public" else prepare_game(game, side)[1]
        assert set(decisions) == {str(d["ply"]) for d in labels}
        net = 0
        saved = False
        for d in labels:
            row = decisions[str(d["ply"])]
            counts["turns"] += 1
            if "native" not in row:
                counts["missing"] += 1
                continue
            original, choice = row["native"], row["proposal"]
            assert original in d["legal"] and choice in d["legal"]
            counts[row["reason"]] += 1
            dead = set(d["loses"])
            if len(dead) == len(d["legal"]):
                counts["forced"] += 1
                continue
            counts["nativeFatal"] += int(original in dead)
            counts["candidateFatal"] += int(choice in dead)
            if original == choice:
                continue
            gain = int(original in dead) - int(choice in dead)
            counts["changedToHistorical"] += int(choice == row["observed"])
            counts["outsideNativeSupport"] += int(row["nativeMass"] == 0)
            counts["saves"] += int(gain > 0)
            counts["harms"] += int(gain < 0)
            counts["quietHarms"] += int(gain < 0 and not d["attacked"])
            net += gain
            saved |= gain > 0
            examples.append(dict(id=gid, side=side, ply=d["ply"], original=original, choice=choice,
                                 gain=gain, attacked=d["attacked"], nativeMass=row["nativeMass"]))
        counts["gamesSaved"] += int(saved)
        by_game.append(dict(id=gid, side=side, opponent=opponent, net=net))
        strata[opponent, side].append(net)
    rng = random.Random(2472401001)
    boot = sorted(100 * mean(v for values in strata.values() for v in rng.choices(values, k=len(values)))
                  for _ in range(4000))
    interval = [boot[99], boot[3899]]
    net = counts["saves"] - counts["harms"]
    assert net == counts["nativeFatal"] - counts["candidateFatal"] == sum(r["net"] for r in by_game)
    return dict(games=len(by_game), omitted=sealed["omitted"], counts=dict(counts), net=net,
                netPer100=100 * net / len(by_game), interval=interval, origins=by_game, switches=examples,
                decisions=hash_file(path), advance=net >= 4 and counts["gamesSaved"] >= 5
                and counts["quietHarms"] <= 1 and interval[0] > 0)


if __name__ == "__main__":
    with compute_slot("Evaluate independent strong-team escape proposals on private v7 decisions"):
        DEST.mkdir(exist_ok=True)
        policy = FieldEscape()
        for panel in ("public", "natural"):
            seal(panel, policy)
        for panel in ("public", "natural"):
            result = score(panel)
            save(DEST / (panel + "-result.json"), result)
            print(panel, {k: v for k, v in result.items() if k not in ("switches", "origins")}, flush=True)
