"""Opt-in frozen-policy experiment: exclude certified immediate king losses.

This does not learn a head or assume unobserved cells are empty. It preserves
the actor's relative probabilities over actions without a certificate. If every
action is certified, it retains the original distribution. Defaults are off.
"""
import chess
import torch

from .model import Policy
from .private import PROMOTIONS, SYMBOLS
from .private_tactics import certify


class CertifiedPolicy(Policy):
    def __init__(self, memory_size=128, enabled=False):
        super().__init__(memory_size)
        self.register_buffer('certificate_enabled',torch.tensor(bool(enabled)))

    @classmethod
    def from_base(cls, model, enabled=False):
        wrapped=cls(model.memory_size,enabled)
        missing,unexpected=wrapped.load_state_dict(model.state_dict(),strict=False)
        if missing!=['certificate_enabled'] or unexpected:
            raise ValueError('Expected an unmodified base policy')
        return wrapped.eval()

    def observe(self, features, hidden):
        state,spatial=super().observe(features,hidden)
        # Carry the current private view explicitly, never in a mutable cache.
        # Canonical orientation makes either player's own pieces uppercase.
        return state,torch.cat((spatial,features[:,:13].flatten(2).transpose(1,2)),dim=-1)

    def decision(self, hidden, spatial, actions, mask):
        if spatial.shape[-1]!=45:raise ValueError('Missing explicit private-view planes')
        if bool(self.certificate_enabled):
            mask=self.allowed_mask(spatial,actions,mask)
        return super().decision(hidden,spatial[:,:,:32],actions,mask)

    @staticmethod
    def allowed_mask(spatial,actions,mask):
        known=spatial[:,:,32:].detach().cpu().numpy()
        options=actions.detach().cpu().numpy();valid=mask.detach().cpu().numpy()
        allowed=valid.copy()
        for row in range(len(valid)):
            view=[]
            for square in range(64):
                cells=known[row,square];pieces=[i for i in range(12) if cells[i]==1]
                if len(pieces)>1 or any(v not in (0,1) for v in cells):
                    raise ValueError('Invalid current private-view encoding')
                if not cells[12]:
                    if pieces:raise ValueError('Hidden square contains a visible piece')
                    view.append('?')
                else:view.append(SYMBOLS[pieces[0]] if pieces else '-')
            indices=[i for i,value in enumerate(valid[row]) if value]
            moves=tuple(chess.Move(int(options[row,i,0]),int(options[row,i,1]),
                promotion=PROMOTIONS[int(options[row,i,2])]).uci() for i in indices)
            flags=[certify(''.join(view),True,m,moves).certified_loss for m in moves]
            if not all(flags):
                for i,flag in zip(indices,flags):allowed[row,i]=not flag
        return torch.as_tensor(allowed,device=mask.device,dtype=torch.bool)
