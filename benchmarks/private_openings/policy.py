"""Opening decisions from a player's own observation and action history."""
import hashlib


def history_key(side, observations, own_moves):
    ply = len(observations) - 1
    if side not in ("white", "black") or not 0 <= ply < 8:
        return None
    if (ply % 2 == 0) != (side == "white") or len(own_moves) != ply // 2:
        return None
    transcript = "|".join([side, *observations, *own_moves])
    return hashlib.sha256(transcript.encode("ascii")).hexdigest()


def choose(table, side, observations, own_moves, legal):
    key = history_key(side, observations, own_moves)
    entry = table.get(key)
    return entry["move"] if entry and entry["move"] in legal else None
