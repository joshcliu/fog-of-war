"""Validate the portable Black table on historical private paths and real v7 choices."""
from collections import Counter
import json
from pathlib import Path

from benchmarks.greek_gift_model.black_repertoire import BlackRepertoire
from benchmarks.greek_gift_model.collect_month import OUT as ARCHIVE
from benchmarks.greek_gift_model.opening_book import OpeningBook
from benchmarks.greek_gift_model.prepare_defense import OUT, ROOT, compute_slot, hash_file, read, save
from benchmarks.public_policy.private_stream import Stream
from benchmarks.v7_opening_clocks.phase_profile import REPLAY
from referee import FowBoard, fow_moves, observation

HERE = Path(__file__).resolve().parent
DESIGN = HERE / "black_repertoire_protocol.json"
DEST = OUT / "black-repertoire"


def strong_entries(table):
    result = {}
    for key, entry in table.items():
        votes = entry["moves"]
        leader = max(votes, key=votes.get)
        support = sum(votes.values())
        if entry["teams"] >= 2 and support >= 5 and votes[leader] * 5 >= 4 * support:
            result[key] = dict(move=leader, count=votes[leader], total=support, teams=entry["teams"])
    return result


def black_turns(game):
    board = FowBoard()
    stream = Stream("black")
    history = OpeningBook({}, "black", 0)
    frames = game["frames"]
    pending = []
    for ply in range(min(12, len(frames) - 1)):
        frame = frames[ply]
        private = frame["black"]
        assert private == observation(board, False)
        pending.append(private)
        move = frames[ply+1]["move"]
        features = stream.observe(private, frame["clocks"][1])
        if features:
            legal = set(features["legal"])
            assert legal == {m.uci() for m in fow_moves(board)} and move in legal
            key = history.observe(pending)
            yield key, pending, legal, move
            history.commit(move)
            stream.record(move)
            pending = []
        board.push(board.parse_uci(move))


def main():
    table_file = OUT / "month/book.json"
    table = strong_entries(read(table_file))
    refs = {r["id"]: r for r in read(ARCHIVE/"manifest.json")["games"]}
    trained, heldout = set(), set()
    actual = Counter()
    menus = {}
    decisions = []
    historical_positions = 0
    development_seats = set()
    DEST.mkdir(exist_ok=True)
    for entry in read(ARCHIVE/"selection.json"):
        version = entry["blackVersion"]
        if entry["black"] != "Greek Gift" or version not in (25, 27, 28, 29, 30):
            continue
        gid = entry["id"]
        path = ROOT / refs[gid]["path"]
        assert hash_file(path) == refs[gid]["sha256"]
        game = read(path)
        assert game["id"] == gid and game["black"] == "Greek Gift" and game["blackVersion"] == version
        is_train = version != 30
        (trained if is_train else heldout).add(gid)
        trace = REPLAY/"histories"/gid/"native.jsonl"
        if not is_train and trace.is_file():
            development_seats.add(gid)
            native = [json.loads(line) for line in trace.read_text().splitlines()]
            accepted = read(trace.parent/"accepted.json")
        else:
            native = None
        policy = BlackRepertoire(table)
        live = True
        for i, (key, views, legal, action) in enumerate(black_turns(game), 1):
            target = table.get(key)
            if is_train:
                if target:
                    assert target["move"] in legal and legal == menus.setdefault(key, legal)
                continue
            historical_positions += 1
            if target:
                assert key in table and target["move"] in legal
                actual["qualified"] += 1
                actual["expertMatches"] += int(target["move"] == action)
            if native is None:
                continue
            n = native[i-1]
            assert accepted[i-1]["move"] == n["move"] and n["decision"] == i and n["move"] in legal
            move, info = policy.propose(views, n["move"], n["decisionSource"])
            assert info["openingKey"] == key and move in legal
            decisions.append(dict(id=gid, team=game["white"], turn=i, native=n["move"], historical=action,
                                  choice=move, validUntilHere=live, **info))
            live = live and action == move
            policy.record(action)
    assert not trained.intersection(heldout) and len(heldout) == 254 and len(development_seats) == 40
    # Only Black private keys actually encountered during training go into the portable table.
    portable = {k:table[k] for k in sorted(menus)}
    assert all(row["bookCandidate"] is None or row["openingKey"] in portable for row in decisions)
    switches = [r for r in decisions if r["native"] != r["choice"]]
    games = {r["id"] for r in switches}
    post = {r["id"] for r in switches if r["turn"] > 1}
    report = dict(trainingGames=len(trained), heldOutGames=len(heldout), portableKeys=len(portable),
                  heldOutDecisions=historical_positions, privateEligible=actual["qualified"],
                  expertMatches=actual["expertMatches"], nativeGames=len(development_seats), nativeDecisions=len(decisions),
                  switches=len(switches), gamesSwitched=len(games), postOpenerGamesSwitched=len(post),
                  firstPathSwitches=sum(r["validUntilHere"] for r in switches),
                  onPathSwitchGames=len({r["id"] for r in switches if r["validUntilHere"]}),
                  vetoes=sum(r["bookReason"]=="native-tactic" for r in decisions),
                  matchesExpertOnSwitches=sum(r["historical"]==r["choice"] for r in switches),
                  qualifies=len(games)>=10 and len(post)>=2, sourceTable=hash_file(table_file), design=hash_file(DESIGN))
    save(DEST/"table.json", portable)
    save(DEST/"decisions.json", decisions)
    save(DEST/"qualification.json", report)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    with compute_slot("Check Black opening policy against all training and development private histories"):
        main()
