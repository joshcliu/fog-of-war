"""First- and second-decision interventions using the player's own private stream."""
import hashlib
import chess
from uniform_random import ObservationTracker

def event(history,kind,value):
    return hashlib.sha256((history+kind+value).encode()).hexdigest()

class Opening:
    def __init__(self,side,policy):
        self.side=side
        self.track=ObservationTracker(side=="w")
        self.key=side
        self.policy=policy
        self.turn=0

    def choose(self,views,native,source):
        self.turn+=1
        for v in views:
            self.track.observe(v)
            self.key=event(self.key,"o",v)
        menu=sorted(m.uci() for m in self.track.legal_moves())
        if native not in menu:raise ValueError("native action missing from legal private menu")
        at=self.key
        first=self.policy.get("first")
        target=first if self.turn==1 else self.policy.get("second") if at==self.policy.get("key") else None
        if target and target not in menu:raise ValueError("book action outside its enrolled private menu")
        move=chess.Move.from_uci(native)
        win=self.track.current[move.to_square].lower()=="k"
        choice=target if target and source=="search" and not win else native
        self.track.record_move(chess.Move.from_uci(choice))
        self.key=event(self.key,"a",choice)
        return choice,dict(bookKey=at,bookLegal=menu,bookNative=native,bookTarget=target,bookChoice=choice)
