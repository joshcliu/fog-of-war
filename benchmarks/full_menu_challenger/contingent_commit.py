"""A two-ply private plan bound to the exact decision that constructed it."""
from dataclasses import dataclass
import hashlib


def private_key(side, observations, own_moves):
    digest = hashlib.sha256()
    digest.update(side.encode())
    for ply, view in enumerate(observations):
        if len(view) != 64:
            raise ValueError('each observation must describe 64 squares')
        digest.update(view.encode())
        digest.update(own_moves.get(str(ply), '').encode())
        digest.update(b'\x00')
    return digest.hexdigest()


@dataclass
class Followup:
    origin_ply: int
    private_origin: str
    first_move: str
    by_view: dict

    def lookup(self, side, observations, own_moves, legal_moves):
        if len(observations) != self.origin_ply + 3:
            return None
        if own_moves.get(str(self.origin_ply)) != self.first_move:
            return None
        # The first move is outside the history that was available at its origin.
        previous_moves = {k:v for k,v in own_moves.items() if int(k) < self.origin_ply}
        if private_key(side, observations[:-2], previous_moves) != self.private_origin:
            return None
        view = '|'.join(observations[-2:])
        action = self.by_view.get(view)
        return action if action in legal_moves else None
