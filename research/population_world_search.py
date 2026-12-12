"""Search against whole opponent policies which persist along each simulated line."""
from collections import Counter, defaultdict
from copy import deepcopy
from hashlib import sha256
from pathlib import Path
import math

import chess
import numpy as np
from referee import FowBoard, fow_moves, observation, outcome, position_key
from research.apprentice_world_search import WorldSearch, advance
from research.joint_history_player import PrivateHistory


class PopulationSearch:
    def __init__(self, hero_path, directory, styles, pooled=False):
        self.hero = WorldSearch(hero_path)
        self.opponents = {}
        for label in (["pooled"] if pooled else styles):
            self.opponents[label] = WorldSearch(Path(directory)/(label+".pt"))
        self.line_types = ["pooled"]*len(styles) if pooled else list(styles)

    def choose(self, packet, actions=None):
        side = packet["white"]
        hero = PrivateHistory(side)
        for i, view in enumerate(packet["views"]):
            hero.observe(view)
            if str(i) in packet["own"]:
                hero.record_move(chess.Move.from_uci(packet["own"][str(i)]))
        assert hero.ply == packet["ply"]
        menu = sorted(hero.tracker.legal_moves(), key=lambda m:m.uci())
        keys = [m.uci() for m in menu]
        native = packet["native"]
        assert native in keys
        if packet["source"]=="emergency":
            return dict(move=native, mode="native")
        counts, utility = packet["counts"],packet["values"]
        if any(k not in counts or counts[k][0]<=0 or not math.isfinite(utility.get(k,math.nan)) for k in keys):
            return dict(move=native, mode="incomplete")
        risk = {k:counts[k][1]/counts[k][0] for k in keys}
        if actions is None:
            proposed,_ = self.hero.evaluate([(hero,menu)])[0]
            eligible = [keys[i] for i in np.argsort(-np.array(proposed), kind="stable") if risk[keys[i]]<=risk[native]]
            actions = list(dict.fromkeys([native,*eligible[:2],max(eligible,key=utility.get)]))
        assert native in actions and all(k in keys and risk[k]<=risk[native] for k in actions)
        candidates = sorted(set(packet["roots"]),key=lambda fen:sha256((packet["digest"]+fen).encode()).digest())
        worlds = []
        for fen in candidates:
            board = FowBoard(fen)
            if (board.turn==side and observation(board,side)==packet["views"][-1]
                    and sorted(m.uci() for m in fow_moves(board))==keys
                    and outcome(board,Counter({position_key(board):1})) is None):
                worlds.append((fen,board))
                if len(worlds)==4:
                    break
        if not worlds or len(actions)==1:
            return dict(move=native,mode="no-comparison",worlds=len(worlds))
        branches = []
        for fen,root in worlds:
            defender = PrivateHistory(not side)
            defender.tracker.rights = root.castling_rights & root.occupied_co[not side]
            defender.observe(observation(root,not side))
            for line,label in enumerate(self.line_types):
                # Common quantiles across all proposed moves and both model conditions.
                quantiles = [int.from_bytes(sha256(f"{packet['digest']}/{fen}/{line}/{t}".encode()).digest()[:8],"big")/2**64 for t in (0,1)]
                for key in actions:
                    b = root.copy(stack=False)
                    branch = dict(action=key,type=label,board=b,heroes={side:deepcopy(hero),not side:deepcopy(defender)},
                                  counts=Counter({position_key(b):1}),value=None,quantiles=quantiles)
                    advance(branch,chess.Move.from_uci(key),side)
                    branches.append(branch)
        checked = 0
        replies = defaultdict(Counter)
        for depth in range(3):
            groups = defaultdict(list)
            for br in branches:
                if br["value"] is None:
                    label = "hero" if br["board"].turn==side else br["type"]
                    groups[label].append(br)
            for label, group in groups.items():
                model = self.hero if label=="hero" else self.opponents[label]
                queries = []
                for br in group:
                    b=br["board"]
                    history=br["heroes"][b.turn]
                    legal=sorted(history.tracker.legal_moves(),key=lambda m:m.uci())
                    assert set(legal)==set(fow_moves(b))
                    queries.append((history,legal))
                for br,(_,moves),(logits,_) in zip(group,queries,model.evaluate(queries)):
                    if label=="hero":
                        index=int(np.argmax(logits))
                    else:
                        prob=np.exp(np.asarray(logits)-max(logits))
                        cdf=np.cumsum(prob/prob.sum())
                        index=min(len(moves)-1,int(np.searchsorted(cdf,br["quantiles"][depth//2],side="right")))
                        if depth==0:
                            replies[br["action"]][moves[index].uci()] += 1
                    advance(br,moves[index],side)
                    checked += 1
        live=[br for br in branches if br["value"] is None]
        queries=[]
        for br in live:
            assert br["board"].turn==side
            history=br["heroes"][side]
            menu=sorted(history.tracker.legal_moves(),key=lambda m:m.uci())
            assert set(menu)==set(fow_moves(br["board"]))
            queries.append((history,menu))
        for br,(_,value) in zip(live,self.hero.evaluate(queries)):
            br["value"]=value
        roll={key:float(np.mean([br["value"] for br in branches if br["action"]==key])) for key in actions}
        scores={key:.5*(roll[key]+(1+np.clip(utility[key],-1.,1.))/2) for key in actions}
        return dict(move=max(actions,key=scores.get),mode="population",worlds=len(worlds),lines=len(branches),
                    menuChecks=checked+len(live),roll=roll,scores=scores,replies={k:dict(v) for k,v in replies.items()})
