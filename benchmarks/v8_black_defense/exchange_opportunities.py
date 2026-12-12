"""Count observable opportunities to prepare an exchange across Black's next turn."""
from collections import Counter
import json
from pathlib import Path
import sys

from benchmarks.v8_black_defense.tempo_audit import chess, read_games


def count(directory):
    turns, firsts = Counter(), Counter()
    for _, game in read_games(directory):
        frames = game["frames"]
        first = True
        for ply in range(1, len(frames)-1, 2):
            choice = chess.Move.from_uci(frames[ply+1]["move"])
            view = frames[ply]["black"]
            if view[choice.from_square] not in "nbrq" or view[choice.to_square] not in "NBRQ":
                continue
            # Both pieces are visible to Black before it chooses the capture.
            # Its view on the next turn shows whether its piece remains there.
            own = view[choice.from_square]
            if ply+2 >= len(frames):
                event = "no_white_reply"
            else:
                vanished = frames[ply+2]["black"][choice.to_square] != own
                reply = chess.Move.from_uci(frames[ply+2]["move"])
                assert vanished == (reply.to_square == choice.to_square)
                if ply+3 >= len(frames):
                    event = "ended_before_black_moved_again"
                else:
                    event = "recaptured" if vanished else "survived"
            turns[event] += 1
            if first:
                firsts[event] += 1
                first = False
    return dict(allObservedBlackCaptures=turns,
                firstQualifyingCapturePerGame=firsts,
                definition="Black actually chose a knight, bishop, rook or queen capture of a visible White knight, bishop, rook or queen. Recapture is assessed from Black's following observation. No outcome filtering.")


if __name__ == "__main__":
    print(json.dumps(count(Path(sys.argv[1])), indent=2))
