"""Select a four-move objective and respond to each new private sighting."""
import numpy as np
from research.private_action_returns import History

GOALS = ("revealKing","takePiece","advancePawn","moveKing","ordinary")
N_GOALS = len(GOALS)


def achievement(before, after, move, white):
    """The first event after an own move, using only the mover's two views."""
    king = "k" if white else "K"
    if king not in before and king in after:
        return 0
    if before[move.to_square] in ("nbrq" if white else "NBRQ"):
        return 1
    piece = before[move.from_square].lower()
    dest = move.to_square if white else move.to_square ^ 56
    if piece == "p" and dest//8 >= 5:
        return 2
    if piece == "k":
        return 3
    return 4


def features(history,encoder,moves,phase):
    menu = history.menu(moves,encoder)
    n = len(moves)
    width = len(encoder.w["bias"])
    pooled = menu.features[0,:width]
    state = np.concatenate([pooled,np.eye(4,dtype=np.float32)[phase]])
    directions = menu.features[:,2*width:].reshape(n,16,6)
    flip = 0 if history.white else 56
    source = np.array([m.from_square^flip for m in moves])
    target = np.array([m.to_square^flip for m in moves])
    pieces = history.view[source].astype(int)-2
    geometry = np.stack([source//8,source%8,target//8,target%8],axis=1)/7
    actions = np.column_stack([menu.features[:,width:2*width],directions.mean(1),directions.max(1),
              np.eye(6)[pieces], geometry, history.view[target]>=8, menu.certain, menu.possible]).astype(np.float32)
    return state,actions,menu.prior.astype(np.float32),menu.certain


def distribution(x, axis=-1):
    p = np.exp(x-x.max(axis=axis,keepdims=True))
    return p/p.sum(axis=axis,keepdims=True)


class GoalPlayer:
    def __init__(self, path):
        with np.load(path,allow_pickle=False) as archive:
            self.weights = {k:archive[k] for k in archive.files}

    def heads(self,state,features,prior):
        def linear(name,x):
            return x @ self.weights[name+".weight"].T + self.weights[name+".bias"]
        hidden = np.maximum(linear("state",state),0)
        move = np.maximum(linear("action",features)+hidden,0)
        values = np.clip(linear("value",hidden),-40,40)
        return linear("mix",hidden), 1/(1+np.exp(-values)), prior[:,None]+linear("options",move)


class GoalSeat:
    def __init__(self,white,encoder,model,arm,seed,temperature):
        self.history = History(white)
        self.encoder = encoder
        self.model = model
        self.arm = arm
        self.temperature = temperature
        self.phase = 0
        self.goal = None
        plans,actions = np.random.SeedSequence(seed).spawn(2)
        self.plan_rng = np.random.default_rng(plans)
        self.action_rng = np.random.default_rng(actions)
        self.choices = []

    def choose(self):
        moves = sorted(self.history.tracker.legal_moves(),key=lambda m:m.uci())
        state,actions,prior,certain = features(self.history,self.encoder,moves,self.phase)
        mix,values,logits = self.model.heads(state,actions,prior)
        assert np.isfinite(logits).all() and np.isfinite(values).all() and np.isfinite(mix).all()
        allowed = np.flatnonzero(~certain)
        if not len(allowed):
            allowed = np.arange(len(moves))
        policies = distribution(logits[allowed],axis=0)
        if self.phase==0 and self.arm in ("persistent","return"):
            weights = mix+values/self.temperature if self.arm=="return" else mix
            self.goal = int(self.plan_rng.choice(N_GOALS,p=distribution(weights.astype(float))))
        if self.arm=="prior":
            ranks = prior[allowed]
        elif self.arm=="marginal":
            ranks = policies @ distribution(mix)
        elif self.arm in ("persistent","return"):
            ranks = policies[:,self.goal]
        else:
            raise ValueError(self.arm)
        k = min(3,len(allowed))
        order = np.argsort(-ranks,kind="stable")[:k]
        mass = np.array([.80,.14,.06])[:k]
        pick = int(self.action_rng.choice(k,p=mass/mass.sum()))
        chosen = moves[allowed[order[pick]]]
        self.choices.append((self.phase,self.goal,chosen.uci()))
        self.phase = (self.phase+1)%4
        return chosen,moves
