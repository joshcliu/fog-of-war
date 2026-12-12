"""Private-history joint *placement* proposals, not certified belief states.

The autoregressive decoder conditions on earlier proposed squares. Its matched
control replaces every prefix token by START; both retain identical parameters,
history inputs and private inventory masks. Neither inference interface accepts
referee truth. Castling histories, en passant histories and full transcript
compatibility are NOT reconstructed or certified by this component.
"""
from dataclasses import dataclass

import chess
import torch
from torch import nn

from .private import CHANNELS, PrivateStream
from .sighting_belief import SIGHTING_CHANNELS, sighting_planes


class InventoryStream:
    """Count enemy units using only our legal captures from the initial position.

    Promotions change type, not unit count. Unknown enemy promotion types are
    therefore deliberately unconstrained. This is not a cold-position loader.
    """
    def __init__(self, side: bool):
        self.stream = PrivateStream(side)
        self.enemy_total = 16
        self.pending_capture = False
        self.captures = []
        self.view = None

    def observe(self, view: str):
        if self.stream.count == 0:
            # This is the public, fixed initial position, not a hidden game state.
            from referee import FowBoard, observation
            if view != observation(FowBoard(), self.stream.side):
                raise ValueError('Inventory requires the complete stream from move one')
        event = self.stream.observe(view)
        self.enemy_total -= int(self.pending_capture)
        self.pending_capture = False
        self.view = view
        if not 1 <= self.enemy_total <= 16:
            raise ValueError('Nonterminal enemy inventory is inconsistent')
        return event

    def record_move(self, uci: str):
        # Validate before mutating inventory; the private tracker handles EP.
        event = self.stream.last_event
        if event is None or not event.own_turn or self.stream.action_recorded or uci not in event.moves:
            raise ValueError('Expected one privately legal own action')
        move = chess.Move.from_uci(uci)
        actor = self.view[move.from_square]
        target = self.view[move.to_square]
        enemy = 'pnbrqk' if self.stream.side else 'PNBRQK'
        captured = target.lower() if target in enemy else None
        if actor.lower() == 'p' and chess.square_file(move.from_square) != chess.square_file(move.to_square) and target == '-':
            captured = 'p'  # Legal diagonal pawn move onto empty square is EP.
        self.stream.record_move(uci)
        self.pending_capture = captured is not None
        if captured is not None:
            self.captures.append(captured)


@dataclass(frozen=True)
class Constraints:
    known: torch.Tensor       # B,64: -1 hidden; 0 no enemy; 1..6 visible enemy
    hidden: torch.Tensor      # B,64
    hidden_total: torch.Tensor
    hidden_kings: torch.Tensor
    slots_after: torch.Tensor
    required_after: torch.Tensor
    can_empty: torch.Tensor
    can_enemy: torch.Tensor

    @classmethod
    def from_private(cls, features, enemy_totals):
        if features.ndim != 4 or tuple(features.shape[1:]) != (CHANNELS, 8, 8):
            raise ValueError('Expected canonical private features only')
        if not torch.isfinite(features).all() or not ((features == 0) | (features == 1)).all():
            raise ValueError('Private feature planes must be binary and finite')
        flat = features.flatten(2)
        if (flat[:, :12].sum(1) > 1).any():
            raise ValueError('Overlapping observed pieces')
        hidden = flat[:, 12] == 0
        if (flat[:, :12].sum(1)[hidden] != 0).any() or not (flat[:, 5].sum(1) == 1).all():
            raise ValueError('Hidden supplied pieces or missing own king')
        totals = torch.as_tensor(enemy_totals, device=features.device)
        if totals.shape != (len(features),) or not ((totals >= 1) & (totals <= 16) & (totals == totals.long())).all():
            raise ValueError('Enemy totals must come from the private capture ledger')
        enemy = flat[:, 6:12]
        known = torch.where(enemy.sum(1) > 0, enemy.argmax(1) + 1, 0).long()
        known = known.masked_fill(hidden, -1)
        remaining = totals.long() - (known > 0).sum(1)
        kings = 1 - (known == 6).sum(1)
        if not ((remaining >= kings) & (kings >= 0) & (remaining <= hidden.sum(1))).all():
            raise ValueError('Visible inventory contradicts private capture count')
        if (known[:, list(range(8)) + list(range(56, 64))] == 1).any():
            raise ValueError('Observed unpromoted pawn on a back rank')
        # In this game's observation rule a pawn does not see an empty capture
        # diagonal, or an occupied forward square. Visibility therefore supplies
        # occupancy facts even for some squares marked '?'.
        can_empty = torch.ones_like(hidden)
        can_enemy = torch.ones_like(hidden)
        for row in range(len(features)):
            for square in torch.where(flat[row, 0] > 0)[0].tolist():
                rank, file = divmod(square, 8)
                if rank >= 7:
                    raise ValueError('Own unpromoted pawn on final rank')
                forward = square + 8
                if hidden[row, forward]:
                    can_empty[row, forward] = False
                if rank == 1 and known[row, forward] == 0 and flat[row, :6, forward].sum() == 0:
                    if hidden[row, square + 16]:
                        can_empty[row, square + 16] = False
                for offset in (-1, 1):
                    if 0 <= file + offset < 8 and hidden[row, forward + offset]:
                        can_enemy[row, forward + offset] = False
        if not (can_empty | can_enemy).all():
            raise ValueError('Private pawn visibility is contradictory')
        capacity = (hidden & can_enemy).long()
        mandatory = (hidden & ~can_empty).long()
        if not ((remaining >= mandatory.sum(1)) & (remaining <= capacity.sum(1))).all():
            raise ValueError('Private occupancy facts contradict inventory')
        slots = capacity.flip(1).cumsum(1).flip(1) - capacity
        required = mandatory.flip(1).cumsum(1).flip(1) - mandatory
        return cls(known, hidden, remaining, kings, slots, required, can_empty, can_enemy)

    def allowed(self, index, used, used_kings):
        """Prefix counts refer only to hidden squares already decoded."""
        classes = torch.arange(7, device=self.known.device)[None]
        remaining = self.hidden_total[:, None] - used[:, None] - (classes > 0).long()
        kings = self.hidden_kings[:, None] - used_kings[:, None] - (classes == 6).long()
        allowed = ((remaining >= 0) & (kings >= 0) & (remaining >= kings)
                   & (remaining <= self.slots_after[:, index, None])
                   & (remaining >= self.required_after[:, index, None]))
        allowed &= torch.where(classes == 0, self.can_empty[:, index, None], self.can_enemy[:, index, None])
        if index // 8 in (0, 7):
            allowed[:, 1] = False
        fixed = classes == self.known[:, index, None]
        return torch.where(self.hidden[:, index, None], allowed, fixed)

    def masks(self, targets):
        if targets.shape != self.known.shape or targets.dtype != torch.long or not ((targets >= 0) & (targets < 7)).all():
            raise ValueError('Invalid placement tokens')
        occupied = ((targets > 0) & self.hidden).long()
        royal = ((targets == 6) & self.hidden).long()
        used = occupied.cumsum(1) - occupied
        used_kings = royal.cumsum(1) - royal
        masks = torch.stack([self.allowed(i, used[:, i], used_kings[:, i]) for i in range(64)], 1)
        if not masks.gather(2, targets[:, :, None]).all():
            raise ValueError('Placement contradicts private inventory/observation')
        return masks


class JointBelief(nn.Module):
    def __init__(self, memory_size=64):
        super().__init__()
        self.memory_size = memory_size
        self.encoder = nn.Sequential(nn.Conv2d(CHANNELS + SIGHTING_CHANNELS, 16, 3, padding=1), nn.ReLU(),
                                     nn.Conv2d(16, 16, 3, padding=1), nn.ReLU())
        self.summary = nn.Sequential(nn.Flatten(), nn.Linear(16 * 64, memory_size), nn.Tanh())
        self.memory = nn.GRUCell(memory_size, memory_size)
        self.square = nn.Embedding(64, 8)
        self.token = nn.Embedding(8, 8)  # 7 is START, not an output category.
        self.decoder = nn.GRU(memory_size + 16 + 8 + 8, memory_size, batch_first=True)
        self.output = nn.Linear(memory_size, 7)

    def sequence(self, features):
        if features.ndim != 5 or tuple(features.shape[2:]) != (CHANNELS, 8, 8) or len(features) == 0:
            raise ValueError('Expected complete private prefix T,B,C,8,8')
        extra = sighting_planes(features)
        joined = torch.cat((features, extra), 2)
        hidden = features.new_zeros((features.shape[1], self.memory_size))
        states, spatial = [], []
        for event in joined:
            encoded = self.encoder(event)
            hidden = self.memory(self.summary(encoded), hidden)
            states.append(hidden)
            spatial.append(encoded.flatten(2).transpose(1, 2))
        return torch.stack(states), torch.stack(spatial)

    def _contexts(self, hidden, spatial):
        if hidden.ndim != 2 or hidden.shape[1] != self.memory_size or spatial.shape != (len(hidden), 64, 16):
            raise ValueError('Invalid encoded private context')
        coordinate = self.square(torch.arange(64, device=hidden.device))
        return torch.cat((hidden[:, None].expand(-1, 64, -1), spatial,
                          coordinate[None].expand(len(hidden), -1, -1)), -1)

    def teacher_logits(self, hidden, spatial, targets, *, conditioned=True):
        """Training/scoring only. Target at square i never enters logit i."""
        context = self._contexts(hidden, spatial)
        if targets.shape != context.shape[:2] or targets.dtype != torch.long or not ((targets >= 0) & (targets < 7)).all():
            raise ValueError('Expected B,64 training/scoring tokens')
        previous = torch.full_like(targets, 7)
        if conditioned:
            previous[:, 1:] = targets[:, :-1]
        encoded, _ = self.decoder(torch.cat((context, self.token(previous)), -1), hidden[None])
        return self.output(encoded)

    def log_prob(self, hidden, spatial, targets, constraints, *, conditioned=True):
        masks = constraints.masks(targets)
        raw = self.teacher_logits(hidden, spatial, targets, conditioned=conditioned)
        logs = raw.masked_fill(~masks, -torch.inf).log_softmax(-1)
        return logs.gather(2, targets[:, :, None]).squeeze(-1).sum(1)

    @torch.no_grad()
    def sample(self, hidden, spatial, constraints, *, conditioned=True, generator=None):
        """Generate once per context row; caller repeats rows for multiple draws.

        No targets, full boards, rewards or physical opponent moves are accepted.
        Returned labels are proposed piece placements, never certified worlds.
        """
        context = self._contexts(hidden, spatial)
        if constraints.known.shape != (len(hidden), 64):
            raise ValueError('Constraint/context batch mismatch')
        state = hidden[None]
        previous = torch.full((len(hidden),), 7, dtype=torch.long, device=hidden.device)
        used = torch.zeros_like(previous)
        kings = torch.zeros_like(previous)
        tokens, likelihoods = [], []
        for index in range(64):
            inputs = torch.cat((context[:, index], self.token(previous)), -1)[:, None]
            encoded, state = self.decoder(inputs, state)
            allowed = constraints.allowed(index, used, kings)
            if not allowed.any(-1).all():
                raise ValueError('Private inventory cannot be completed')
            logits = self.output(encoded[:, 0]).masked_fill(~allowed, -torch.inf)
            logs = logits.log_softmax(-1)
            chosen = torch.multinomial(logs.exp(), 1, generator=generator).squeeze(1)
            tokens.append(chosen)
            likelihoods.append(logs.gather(1, chosen[:, None]).squeeze(1))
            used += ((chosen > 0) & constraints.hidden[:, index]).long()
            kings += ((chosen == 6) & constraints.hidden[:, index]).long()
            if conditioned:
                previous = chosen
        result = torch.stack(tokens, 1)
        constraints.masks(result)  # Fail closed on inconsistent emitted placements.
        return result, torch.stack(likelihoods, 1).sum(1)
