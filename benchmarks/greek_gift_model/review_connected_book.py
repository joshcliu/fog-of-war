"""Render every supported private opening from the frozen book and its source replays."""
from collections import Counter
import gzip
import json

from benchmarks.greek_gift_model.connected_book_study import DATA, OUT, ROOT, contexts, play
from benchmarks.greek_gift_model.opening_book import OpeningBook


def changes(before, after):
    return ", ".join(
        f"{chr(97 + i % 8)}{1 + i // 8} {old}→{new}"
        for i, (old, new) in enumerate(zip(before, after, strict=True)) if old != new
    ) or "same view"


def render():
    entries = json.loads((OUT / "book.json").read_text())
    manifest = json.loads((DATA / "manifest.json").read_text())
    paths = {game["id"]: ROOT / game["path"] for game in manifest["games"]}
    cases = json.loads((OUT / "version30.json").read_text())
    appearances = Counter(row["key"] for case in cases for row in case["rows"] if row["covered"])
    lines = [
        "# Greek Gift opening repertoire",
        "",
        "Each row describes a decision Fogitos can recognize from its own earlier moves and private views. "
        "After each own move the next entry describes what changed on the opposing turn. "
        "A question mark means hidden and a dash means visibly empty. Piece letters follow FEN case. "
        "The key used by the player also includes the view immediately after each own move.",
        "",
        "Move counts come from the era used to fit the entry. They exclude moves below the support threshold. "
        "The sample column counts all observations at that history in that era. "
        "The v30 column counts covered decisions in the separate 508 games.",
    ]
    for color in ("white", "black"):
        lines.extend(["", f"## {color.title()}", "", "| Own turn | Private line | Choices and counts | Sample | v30 | Example |",
                      "|---:|---|---|---:|---:|---|"])
        ordered = sorted(
            ((key, val) for key, val in entries.items() if val["side"] == color),
            key=lambda item: (item[1]["turn"], -appearances[item[0]], -item[1]["observations"], item[0]),
        )
        for key, entry in ordered:
            game_id = entry["example"]
            game = json.loads(paths[game_id].read_bytes())
            history = []
            for turn, observed, views, move, _ in contexts(game, color):
                if len(views) == 2:
                    history.append(changes(*views))
                elif turn == 1:
                    history.append("initial view")
                if observed == key:
                    break
                history.append(move)
            else:
                raise ValueError(f"Could not reconstruct {key} in {game_id}")
            moves = sorted(entry["moves"].items(), key=lambda item: (-item[1], item[0]))
            choices = ", ".join(f"{move} ({count})" for move, count in moves)
            example = f"[{game_id}](https://www.mit.edu/~6.7980/fow/?tab=arena&game={game_id})"
            lines.append(f"| {turn} | {' · '.join(history)} | {choices} | {entry['observations']} | {appearances[key]} | {example} |")
    (OUT / "opening-lines.md").write_text("\n".join(lines) + "\n")


def shallow_coverage():
    """Enumerate every opposing reply to our retained first moves using the course rules."""
    referee = play.prior.referee
    entries = json.loads((OUT / "book.json").read_text())
    report = {}
    for side in ("white", "black"):
        seat = side == "white"
        board = referee.FowBoard()
        initial = referee.observation(board, seat)
        white_moves = [None] if seat else list(referee.fow_moves(board))
        lines = Counter()
        replies = {}
        for white_move in white_moves:
            views = [initial]
            if white_move is not None:
                board.push(white_move)
                views.append(referee.observation(board, seat))
            first = OpeningBook({}, side, 0).observe(views)
            for our_move in entries[first]["moves"]:
                board.push_uci(our_move)
                before_reply = referee.observation(board, seat)
                for reply in list(referee.fow_moves(board)):
                    board.push(reply)
                    history = OpeningBook({}, side, 0)
                    history.observe(views)
                    history.commit(our_move)
                    key = history.observe([before_reply, referee.observation(board, seat)])
                    lines[key] += 1
                    replies.setdefault(key, set()).add(reply.uci())
                    board.pop()
                board.pop()
            if white_move is not None:
                board.pop()
        report[side] = dict(
            privateCases=len(lines), coveredCases=sum(key in entries for key in lines),
            legalLines=sum(lines.values()), coveredLegalLines=sum(n for key, n in lines.items() if key in entries),
            cases={key: dict(legalLines=n, opposingReplies=sorted(replies[key]), covered=key in entries)
                   for key, n in lines.items()},
        )
    (OUT / "exhaustive-second-decision.json").write_text(json.dumps(report, indent=2) + "\n")


def review_games(stage):
    assignments = json.loads((OUT / f"{stage}-roster.json").read_text())
    reviews = []
    for _, opponent, side, seed, arm in assignments:
        path = OUT / stage / f"{opponent}-{side}-{seed}-{arm}"
        receipt = json.loads((path / "audit.json").read_text())
        with gzip.open(path / "replay.json.gz", "rt") as replay:
            game = json.load(replay)
        trace = [json.loads(line) for line in (path / "focal.jsonl").read_text().splitlines()]
        decisions = receipt["actions"]
        switched = [
            dict(action, nativeProbability=trace[action["turn"]-1]["strategy"].get(action["move"], 0))
            for action in decisions if action["move"] != action["native"]
        ]
        followed = [action for action in decisions if action["reason"] == "book"]
        followed_turns = [action["turn"] for action in followed]
        changed_on = [action["turn"] for action in switched]
        next_turn = 16 + int(side == "black")
        opening = {}
        if next_turn < len(game["frames"]) - 1:
            frame = game["frames"][next_turn]
            point_values = {"P": 1, "N": 3, "B": 3, "R": 5, "Q": 9}
            material = sum(point_values.get(piece.upper(), 0) * (1 if piece.isupper() else -1)
                           for piece in frame["board"])
            opening = dict(materialLead=material if side == "white" else -material,
                           clock=frame["clocks"][int(side == "black")],
                           visibleSquares=64 - frame[side].count("?"))
        reviews.append(dict(id=receipt["id"], side=side, opponent=opponent, seed=seed,
                            arm=arm, points=receipt["points"], decisionCount=len(trace),
                            bookTurns=followed_turns, changedOn=changed_on,
                            changes=switched, beforeOwnMove9=opening,
                            nativeSearchSecondsOnBookTurns=sum(trace[turn-1].get("searchSeconds", 0) for turn in followed_turns),
                            searchSeconds=sum(float(row.get("searchSeconds", 0)) for row in trace),
                            beliefSeconds=sum(float(row.get("beliefSeconds", 0)) for row in trace)))
    (OUT / f"{stage}-game-review.json").write_text(json.dumps(reviews, indent=2) + "\n")


if __name__ == "__main__":
    render()
    shallow_coverage()
    for stage in ("pilot", "screen"):
        roster = OUT / f"{stage}-roster.json"
        if roster.exists() and len(list((OUT / stage).glob("*/audit.json"))) == len(json.loads(roster.read_text())):
            review_games(stage)
