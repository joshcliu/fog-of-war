"""A player's observation memory, joint reply events and conditional game values."""
import torch
from torch import nn
from torch.nn import functional as F


def response_event(views, terminal):
    after, reply = views.unbind(1)
    lost = ((reply >= 2) & (reply <= 7)).sum(1) < ((after >= 2) & (after <= 7)).sum(1)
    contact = ((reply != after) & ((after >= 8) | (reply >= 8))).any(1)
    return torch.where(terminal.bool(), 0, torch.where(lost, 1, torch.where(contact, 2, 3)))


def project_move(current, action):
    rows = torch.arange(len(current), device=current.device)
    origin, target, promotion = action.unbind(1)
    piece, victim = current[rows,origin], current[rows,target]
    view = current.clone()
    view[rows,origin] = 1
    promo = current.new_tensor([0,6,5,4,3])
    view[rows,target] = torch.where(promotion != 0, promo[promotion], piece)
    castle = (piece == 7) & ((origin-target).abs()==2)
    rook = torch.where(target>origin, 7, 0)
    view[rows[castle],rook[castle]] = 1
    view[rows[castle],((target+origin)//2)[castle]] = 5
    ep = (piece==2) & (origin%8!=target%8) & (victim==1)
    view[rows[ep],target[ep]-8] = 1
    return view


class EventPlayer(nn.Module):
    def __init__(self, hidden=64, blind=False):
        super().__init__()
        self.blind = blind
        self.symbol = nn.Embedding(14,6)
        self.age = nn.Embedding(7,3)
        self.coord = nn.Embedding(64,5)
        self.square = nn.Embedding(65,12)
        self.promotion = nn.Embedding(5,4)
        self.local = nn.Sequential(nn.Linear(20,18), nn.ReLU())
        self.history = nn.Sequential(nn.Linear(64*18+24,hidden),nn.LayerNorm(hidden),nn.SiLU())
        self.policy = nn.Linear(hidden,133)
        self.after = nn.Sequential(nn.Linear(hidden+28,hidden), nn.LayerNorm(hidden),nn.SiLU())
        self.events = nn.Linear(hidden,4)
        self.returns = nn.Linear(hidden,4)
        self.event_embedding = nn.Embedding(4,8)
        self.global_decode = nn.Linear(hidden+8,32)
        self.squares = nn.Sequential(nn.Linear(18+6+5+32,32),nn.SiLU(),nn.Linear(32,28))

    def encode(self, obs, previous, lengths):
        b,t,_ = obs.shape
        ar = torch.arange(b,device=obs.device)
        time = torch.arange(t,device=obs.device)[None,:,None]
        seen = (obs != 0) & (time < lengths[:,None,None])
        last = torch.where(seen,time,-1).amax(1)
        memory = obs.gather(1,last.clamp_min(0)[:,None,:]).squeeze(1).masked_fill(last<0,0)
        age = lengths[:,None]-1-last
        bins = torch.where(last<0,6,(age>0).long()+(age>1)+(age>3)+(age>7)+(age>15))
        current = obs[ar,lengths-1]
        coords = self.coord.weight.expand(b,-1,-1)
        fields = self.local(torch.cat((self.symbol(current),self.symbol(memory),self.age(bins),coords),-1))
        own = (previous[:,:,0] != 64) & (time.squeeze(-1)<lengths[:,None])
        last_action = torch.where(own,time.squeeze(-1),-1).amax(1)
        endpoints = previous[ar,last_action.clamp_min(0),:2].masked_fill(last_action[:,None]<0,64)
        state = self.history(torch.cat((fields.flatten(1),self.square(endpoints).flatten(1)),1))
        return state, fields, current

    def after_move(self, state, action):
        move = torch.cat((self.square(action[:,:2]).flatten(1),self.promotion(action[:,2])),1)
        return self.after(torch.cat((state,torch.zeros_like(move) if self.blind else move),1))

    def predict(self,state,action):
        after = self.after_move(state,action)
        return self.events(after).softmax(-1), self.returns(after).sigmoid()

    def decode(self,after,fields,base,event):
        global_features = self.global_decode(torch.cat((after,self.event_embedding(event)),1))
        coords = self.coord.weight.expand(len(base),-1,-1)
        x = torch.cat((fields,self.symbol(base),coords,global_features[:,None].expand(-1,64,-1)),-1)
        logits = self.squares(x).view(len(base),64,2,14).transpose(1,2)
        return logits + 4.5*F.one_hot(base,14)[:,None].to(logits.dtype)

    def loss(self,sample):
        obs,previous,lengths,action,views,terminal,points = sample
        state,fields,current = self.encode(obs,previous,lengths)
        after = self.after_move(state,action)
        event = response_event(views,terminal)
        base = current if self.blind else project_move(current,action)
        logits = self.decode(after,fields,base,event)
        targets = views.reshape(-1)
        loss = F.cross_entropy(logits.reshape(-1,14),targets)
        pred = self.returns(after).sigmoid()
        selected = pred.gather(1,event[:,None]).squeeze(1)
        event_loss = F.cross_entropy(self.events(after),event)
        policy = self.policy(state).split((64,64,5),1)
        behavior = sum(F.cross_entropy(y,action[:,i]) for i,y in enumerate(policy))
        return loss + .35*event_loss + F.mse_loss(selected,points) + .2*behavior
