"""Private features, bounded candidate set, and a small trainable correction."""
import math
from pathlib import Path
import sys
import chess
import numpy as np
import torch
from torch import nn

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'vendor/mit-starter'))
from uniform_random import ObservationTracker

FEATURES = 24


class Memory:
    def __init__(self, side):
        self.side = side
        self.tracker = ObservationTracker(side)
        self.enemy_king = None
        self.king_age = 1000
        self.own_moves = 0

    def observe(self, view):
        self.tracker.observe(view)
        self.king_age += 1
        symbol = 'k' if self.side else 'K'
        if symbol in view:
            self.enemy_king = view.index(symbol)
            self.king_age = 0
        elif self.enemy_king is not None and view[self.enemy_king] != '?':
            self.enemy_king = None

    def record(self, move):
        self.tracker.record_move(move)
        self.own_moves += 1

    def board(self):
        board = chess.Board(None)
        for square, symbol in enumerate(self.tracker.current):
            if symbol not in '?-':
                board.set_piece_at(square, chess.Piece.from_symbol(symbol))
        board.turn = self.side
        return board


def candidate_rows(offer, memory):
    """Input is bot-produced search statistics and private observation history only."""
    baseline = offer['baseline']
    legal = {m.uci() for m in memory.tracker.legal_moves()}
    if baseline not in legal:
        raise ValueError('Incumbent baseline is outside private legal actions')
    roots = offer.get('rootActions', [])
    for r in roots:
        if r['move'] not in legal or not all(math.isfinite(r[k]) for k in ('utility','probability','visits')):
            raise ValueError('Invalid root offer')
    lookup = {r['move']:r for r in roots}
    if len(lookup) != len(roots): raise ValueError('Duplicate root move')
    if offer.get('fallback') or baseline not in lookup:
        candidates = [{'move':baseline,'utility':0.,'probability':1.,'visits':0.}]
    else:
        base = lookup[baseline]
        # Values are in the incumbent's normalized [-1,1] utility scale.
        # Exclude alternatives more than .15 below the incumbent's chosen move.
        others = sorted((r for r in roots if r['move'] != baseline and r['utility'] >= base['utility']-.15),
                        key=lambda r:(-r['utility'],r['move']))[:3]
        candidates = [base, *others]
    board = memory.board()
    visible_fraction = sum(c != '?' for c in memory.tracker.current)/64
    king = memory.enemy_king
    own_king = board.king(memory.side)
    base_q = candidates[0]['utility']
    rows = []
    for index, r in enumerate(candidates):
        move = chess.Move.from_uci(r['move'])
        piece = board.piece_at(move.from_square)
        target = board.piece_at(move.to_square)
        if piece is None or piece.color != memory.side: raise ValueError('Offered origin is not own piece')
        after = board.copy()
        after.push(move)
        after_king = after.king(memory.side)
        # Unknown squares are empty in this private heuristic board. These are
        # explicitly visibility-limited features, not claims about true safety.
        danger = after_king is None or after.is_attacked_by(not memory.side, after_king)
        pressure = 0 if king is None else len(after.attackers(memory.side, king))
        distance = 0 if king is None else chess.square_distance(move.to_square, king)/7
        before_dist = 0 if king is None else chess.square_distance(move.from_square, king)/7
        forward = ((chess.square_rank(move.to_square)-chess.square_rank(move.from_square)) * (1 if memory.side else -1))/7
        rows.append([
            float(index == 0), float(np.clip(r['utility'], -1, 1)), float(np.clip(r['utility']-base_q,-2,2)),
            float(r['probability']), min(math.log1p(max(0,r['visits']))/10,1),
            *[float(piece.piece_type == p) for p in range(1,7)],
            (target.piece_type/6 if target else 0), float(bool(move.promotion)), forward,
            float(king is not None), min(memory.king_age,20)/20, distance, before_dist-distance,
            min(pressure,4)/4, float(danger), visible_fraction, min(memory.own_moves,100)/100,
            float(own_king is not None and board.is_attacked_by(not memory.side,own_king)),
            float(memory.tracker.current[move.to_square]=='?')])
    features = np.asarray(rows,dtype=np.float32)
    if features.shape != (len(candidates),FEATURES) or not np.isfinite(features).all():
        raise ValueError('Invalid residual feature shape or values')
    return {'features':features, 'moves':[r['move'] for r in candidates]}


class Policy(nn.Module):
    def __init__(self):
        super().__init__()
        self.embed = nn.Sequential(nn.Linear(FEATURES,48),nn.Tanh(),nn.Linear(48,32),nn.Tanh())
        self.actor = nn.Linear(32,1)
        self.critic = nn.Sequential(nn.Linear(32,32),nn.Tanh(),nn.Linear(32,1),nn.Tanh())
        nn.init.zeros_(self.actor.weight)
        nn.init.zeros_(self.actor.bias)

    def forward(self, features, mask):
        hidden = self.embed(features)
        # Enabled training deliberately explores. The disabled adapter, tested
        # separately, is exact incumbent behavior and does not draw this RNG.
        count = mask.sum(-1).clamp(min=1)
        prior = torch.full_like(mask, .2, dtype=features.dtype)/(count[:,None]-1).clamp(min=1)
        prior[:,0] = torch.where(count>1,.8,1.)
        logits = prior.log()+2*torch.tanh(self.actor(hidden).squeeze(-1))
        logits = logits.masked_fill(~mask,-1e9)
        value = self.critic(hidden[:,0]).squeeze(-1)
        return logits,value


def batch(rows, device):
    width = max(len(r['features']) for r in rows)
    x = np.zeros((len(rows),width,FEATURES),dtype=np.float32)
    mask = np.zeros((len(rows),width),dtype=bool)
    for i,r in enumerate(rows):
        n = len(r['features']);x[i,:n]=r['features'];mask[i,:n]=True
    return torch.as_tensor(x,device=device),torch.as_tensor(mask,device=device)


def load_model(path):
    model = Policy()
    model.load_state_dict(torch.load(path,map_location='cpu',weights_only=True)['state'])
    model.eval()
    return model


@torch.no_grad()
def decide(model, row, rng, enabled=True):
    if not enabled:
        return 0, {'selected':0,'logprob':0.,'value':0.}
    logits,value = model(*batch([row],'cpu'))
    probs=logits.softmax(-1)[0].numpy().astype(np.float64);probs/=probs.sum()
    selected=int(rng.choice(len(probs),p=probs))
    return selected, {'selected':selected,'logprob':float(logits.log_softmax(-1)[0,selected]),'value':float(value[0])}
