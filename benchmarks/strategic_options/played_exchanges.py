"""Label the immediate reply to each changed strategic move after a tournament closes."""
import argparse
from collections import Counter, defaultdict
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from benchmarks.strategic_options.register import write_new
from benchmarks.submission_composition.study import read


def square(name):
    return ord(name[0]) - ord("a") + 8 * (int(name[1]) - 1)


def review(out):
    plan = read(out / "protocol.json")
    result = read(out / "review.json")
    assert result["games"] == len(plan["games"]) and result["failures"] == 0
    totals, rows = defaultdict(Counter), []
    for game in plan["games"]:
        if game["arm"] != "option" or game["stage"] != "population":
            continue
        folder = out / "option" / game["id"] / "game"
        frames = read(folder / "replay.json")["frames"]
        audit = read(folder / "audit.json")
        assert audit["passed"]
        for event in audit["verifiedOptions"]:
            ply, kind = event["ply"], event["kind"]
            move = event["actual"]["move"]
            assert frames[ply + 1]["move"] == move
            reply = frames[ply + 2]["move"] if ply + 2 < len(frames) else None
            # A direct capture on the landing square; en passant has a different destination.
            captured = bool(reply and reply[2:4] == move[2:4])
            moved = frames[ply]["board"][square(move[:2])]
            defender = frames[ply+1]["board"][square(reply[:2])] if reply else None
            if captured:
                assert frames[ply+1]["board"][square(move[2:4])].isupper() == moved.isupper()
                assert defender.isupper() != moved.isupper()
            totals[kind].update(decisions=1, checks=int(event["actual"]["givesCheck"]),
                                nativeChecks=int(event["ordinary"]["givesCheck"]),
                                capturedOnReply=int(captured), noPlayedReply=int(reply is None))
            rows.append(dict(game=game["id"], ply=ply, kind=kind, score=event["score"],
                             move=move, piece=moved, reply=reply, answeringPiece=defender,
                             check=event["actual"]["givesCheck"], capturedOnReply=captured,
                             roots=event["roots"], currentWorlds=event["currentWorlds"]))
    write_new(out / "played-exchanges.json", dict(totals=totals, decisions=rows))
    print(dict(totals))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("result_dir", type=Path)
    review(parser.parse_args().result_dir)
