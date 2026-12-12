"""Couple one opponent decision across research forks with identical private inputs."""
from contextlib import ExitStack
from dataclasses import dataclass
import hashlib
import json

from benchmarks.v6_live_forks import family as live


@dataclass
class SavedReply:
    actor: object
    row: dict
    clock_after: float
    signature: dict


class SharedReply:
    """One origin only. A cache entry retains the ordinary opponent after its move."""
    def __init__(self, scope: ExitStack):
        self.scope = scope
        self.entries = {}

    def play(self, game, actors, branch_scope, original_signature, stream):
        """Advance one ply. Call after terminal checks and before either seat advances."""
        side = game.seat
        other = actors[side]
        views = [live.referee.observation(game.board, i == 0) for i in (0, 1)]
        packet = (*game.pending[side], views[side])
        # original_signature covers the cloned seat's private state at the common origin.
        # A private-state fingerprint alone is insufficient across origins or RNG streams.
        key = (side, stream, json.dumps(original_signature, sort_keys=True), packet, game.clocks[side])
        receipt = dict(inputSha256=hashlib.sha256(repr(key).encode()).hexdigest(),
                       reused=key in self.entries, stored=False)
        if key not in self.entries:
            row, failure = live.decide(game, actors)
            if failure:
                return failure, receipt
            after = game.clocks[side]
            failure = live.commit(game, row)
            if failure or other.context is None:
                return failure, receipt
            saved, signature = other.snapshot()
            self.scope.callback(saved.close)
            self.entries[key] = SavedReply(saved, row, after, signature)
            receipt.update(stored=True, reply=row["move"], after=after)
            return None, receipt

        saved = self.entries[key]
        replica, signature = saved.actor.snapshot()
        branch_scope.callback(replica.close)
        if signature != saved.signature:
            raise RuntimeError("Cached post-reply seat changed")
        actors[side] = replica
        for i, view in enumerate(views):
            game.pending[i].append(view)
        game.wire_input[side].extend([*game.pending[side], str(game.clocks[side])])
        game.pending[side] = []
        game.clocks[side] = saved.clock_after
        failure = live.commit(game, saved.row)
        if failure:
            raise RuntimeError("A shared private reply was illegal in this branch")
        receipt.update(reply=saved.row["move"], after=saved.clock_after)
        return None, receipt
