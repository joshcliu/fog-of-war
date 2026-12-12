"""Per-process adapter for the release. Each sampled tree node carries our private memory."""
from collections import Counter
from pathlib import Path
import numpy as np
from full_menu_player import Player, move_features, native_views, private_view


class SearchTree:
    def __init__(self, native, actor):
        self.native = native
        self.actor = actor
        self.context = {}
        self.pending = {}

    def __getattr__(self, name):
        return getattr(self.native, name)

    def add_root_from_fen(self, fen):
        node = self.native.add_root_from_fen(fen)
        self.context[node] = (self.actor.view, self.actor.memory, self.actor.history.ply)
        return node

    def expand_node(self, node, white):
        import fow_bounded
        assert white == self.actor.side
        children = self.native.expand_node(node, white)
        if not children:
            return children
        current, memory, ply = self.context.pop(node)
        our_turn = (ply % 2 == 0) == white
        model = self.actor.model
        counts = self.actor.work
        if self.actor.ordering and our_turn:
            flip = 0 if white else 56
            raw = np.asarray([r[:3] for r in children], dtype=np.int64)
            origins = raw[:,0] ^ flip
            targets = raw[:,1] ^ flip
            # The MIT policy was trained with king-to-c/g notation. Some native
            # boards encode castling as king-to-friendly-rook instead.
            castles = (origins == 4) & (current[origins] == 7) & (current[targets] == 5)
            targets = np.where(castles,np.where(targets > origins,6,2),targets)
            ids = move_features(current,origins,targets,np.maximum(0,raw[:,2]-1))
            state = model.states(current,memory,True,ply)[0]
            logits = model.policy(state,ids)
            weights = np.exp(np.clip(logits - logits.max(),-40,0))
            self.native.set_private_prior(node,weights.tolist())
            counts["orderedNodes"] += 1
        views = native_views([r[6 if white else 7] for r in children],white)
        memories = np.where(views,views,memory)
        for i,r in enumerate(children):
            if not r[4]:
                self.context[r[3]] = (views[i],memories[i],ply+1)
        if self.actor.evaluation:
            states = model.states(views,memories,not our_turn,ply+1)
            self.pending[node] = (model.values(states), np.array([not r[4] for r in children]))
        fow_bounded.check()
        return children

    def seed_expansion(self, node, values, white):
        if self.actor.evaluation:
            forecast, live = self.pending.pop(node)
            old = np.asarray(values,dtype=np.float64)
            new = np.where(live,.75 * old + .25 * forecast,old)
            self.actor.work["evaluatedLeaves"] += int(live.sum())
            self.actor.work["changedLeaves"] += int((np.abs(new-old)>1e-7).sum())
            values = new.tolist()
        return self.native.seed_expansion(node, values, white)


def install(mode, model_file):
    if mode == "native":
        return
    if mode not in ("ordering","value","both"):
        raise ValueError(mode)
    from benchmarks.misty_catastrophe_shortcircuit import policy
    import fow_bounded
    model = Player(Path(model_file))
    original = fow_bounded.wrap_eq
    active = None

    def wrap(native):
        protected = original(native)
        if active is None:
            return protected
        active.tree = SearchTree(protected,active)
        return active.tree

    class Controller(policy.Controller):
        def __init__(self,*args,**kwargs):
            super().__init__(*args,**kwargs)
            self.ordering = mode in ("ordering","both")
            self.evaluation = mode in ("value","both")
            self.model = model
            self.memory = np.zeros(64,dtype=np.uint8)
            self.tree = None

        def accept(self, observations):
            super().accept(observations)
            for text in observations:
                self.view = private_view(text,self.side)
                self.memory = np.where(self.view,self.view,self.memory)

        def play(self,*args,**kwargs):
            nonlocal active
            assert active is None
            self.work = Counter()
            active = self
            try:
                move,row = super().play(*args,**kwargs)
                # Logging runs after the deadline context has closed.
                draws = self.tree.native.private_priority_draws() if self.tree is not None else 0
                row["fullMenuSearch"] = dict(mode=mode, priorityDraws=draws, **self.work)
                return move,row
            finally:
                self.tree = None
                active = None

    policy.Controller = Controller
    fow_bounded.wrap_eq = wrap
