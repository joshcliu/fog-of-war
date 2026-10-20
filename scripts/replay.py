"""Print a replay position as truth or as either player's observation."""
import argparse
import json
from pathlib import Path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("replay", type=Path)
    parser.add_argument("--ply", type=int, default=-1)
    parser.add_argument("--view", choices=["board", "white", "black"], default="white")
    args = parser.parse_args()
    replay = json.loads(args.replay.read_text())
    frame = replay["frames"][args.ply]
    print(f"{replay['white']} vs {replay['black']}: {replay['result']} ({replay['reason']})")
    print(f"Ply {frame['ply']}; last move {frame['move']}; view {args.view}")
    board = frame[args.view]
    for rank in range(7, -1, -1):
        print(rank + 1, " ".join(board[8 * rank:8 * rank + 8]))
    print("  a b c d e f g h")


if __name__ == "__main__":
    main()
