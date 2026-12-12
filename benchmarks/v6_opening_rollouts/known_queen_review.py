"""Price a common private defense one turn before the observed d-file opening loss."""
from pathlib import Path
import gzip
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / "vendor/mit-starter")]
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.defensive_time.common_escape import action_risk
from benchmarks.v6_opening_rollouts.early_loss_review import rebuild

def review(folder):
    game_id = "first-2141320108-white-e2e4"
    replay = folder / "first" / game_id / "replay.json.gz"
    game = json.loads(gzip.decompress(replay.read_bytes()))
    frames = game["frames"][:5]
    views = [f["white"] for f in frames]
    actual_own = {0: frames[1]["move"], 2: frames[3]["move"]}
    states, histories = rebuild(True, views, actual_own, {})
    assert len(states) == 1
    fen, (board, _) = next(iter(states.items()))
    assert board.turn and len(views) == 5
    scored = {}
    for move in referee.fow_moves(board):
        scored[move.uci()] = action_risk([fen], move.uci())
    chosen = game["frames"][5]["move"]
    return dict(game=game_id, ownMoves=list(actual_own.values()), decision=3, states=1, compatibleHistories=histories,
                inferredFen=fen, played=chosen, actions=scored,
                scope="Uniform legal replies and attack-focused stress are scenarios. Neither estimates terminal game points.")

if __name__ == "__main__":
    with compute_slot("Price third-move private defenses in the early queen loss"):
        result = review(Path(sys.argv[1]))
        output = ROOT / "results/local-v6-opening-rollout-audits-2026-11-21-v1/known-queen.json"
        if output.exists():
            assert json.loads(output.read_text()) == result
        else:
            output.write_text(json.dumps(result, indent=2) + "\n")
        print(result["played"], len(result["actions"]))

