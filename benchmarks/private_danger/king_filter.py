"""Track the enemy king through private observations with a 64-square forward filter."""
import chess


NEIGHBORS = [tuple(chess.scan_forward(chess.BB_KING_ATTACKS[s])) for s in range(64)]


def phase(ply):
    return 0 if ply < 20 else 1 if ply < 60 else 2


class KingFilter:
    def __init__(self, white, rates=None):
        self.white = white
        self.enemy = "k" if white else "K"
        self.home = chess.E8 if white else chess.E1
        self.mass = {self.home:1.}
        self.view = None
        self.ply = -1
        self.rates = rates

    def accept(self, view):
        self.ply += 1
        enemy_moved = self.ply>0 and (self.ply%2==0)==self.white
        visible = view.find(self.enemy)
        allowed = {visible} if visible>=0 else {i for i,v in enumerate(view) if v=="?"}
        if enemy_moved:
            prior=self.view
            lost=[s for s,v in enumerate(prior) if v.isalpha() and v.isupper()==self.white
                  and not (view[s].isalpha() and view[s].isupper()==self.white)]
            rates=self.rates[phase(self.ply-1)] if self.rates is not None else None
            new={}
            def add(dst,w):
                if dst in allowed and w>0:
                    new[dst]=new.get(dst,0.)+w
            for sq,mass in self.mass.items():
                # On an ordinary enemy capture the king can stay while a different piece captures.
                add(sq,mass*(rates[0] if rates else 1.))
                destinations=[]
                for dst in NEIGHBORS[sq]:
                    if prior[dst].isalpha() and prior[dst].isupper()!=self.white:
                        continue
                    own_occupant=prior[dst].isalpha() and prior[dst].isupper()==self.white
                    if own_occupant and dst not in lost:
                        continue
                    destinations.append(dst)
                for dst in destinations:
                    if not lost or lost==[dst]:
                        add(dst,mass*(rates[1]/len(destinations) if rates else 1.))
                if sq==self.home and not lost:
                    castles=[]
                    for offset, rook, clear in ((-2,-4,(-1,-2,-3)),(2,3,(1,2))):
                        if prior[sq+rook] not in ("?","r" if self.white else "R"):
                            continue
                        if all(prior[sq+i] in ("?","-") for i in clear):
                            castles.append(sq+offset)
                    for dst in castles:
                        add(dst,mass*(rates[2]/len(castles) if rates else 1.))
            self.mass=new
        else:
            self.mass={s:p for s,p in self.mass.items() if s in allowed}
        total=sum(self.mass.values())
        if total<=0:
            raise ValueError(f"private king filter exhausted at ply {self.ply}")
        self.mass={s:p/total for s,p in self.mass.items()}
        self.view=view

    def adjacent_risk(self, move):
        src,dst=chess.parse_square(move[:2]),chess.parse_square(move[2:4])
        king=self.view.index("K" if self.white else "k")
        if src==king:
            king=dst
        return sum(self.mass.get(s,0.) for s in NEIGHBORS[king])
