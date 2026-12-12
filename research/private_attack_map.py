"""Estimate attack probabilities on a proposed board from a single player's private view."""
from collections import defaultdict
from functools import lru_cache
import json

DIRECTIONS=((0,1),(1,1),(1,0),(1,-1),(0,-1),(-1,-1),(-1,0),(-1,1),
            (1,2),(2,1),(2,-1),(1,-2),(-1,-2),(-2,-1),(-2,1),(-1,2))

@lru_cache(maxsize=1024)
def ray(square,lane):
    dx,dy=DIRECTIONS[lane]
    x,y=square%8,square//8
    cells=[]
    for distance in range(1,8):
        x+=dx
        y+=dy
        if not (0<=x<8 and 0<=y<8):
            break
        if lane>=8:
            cells.append((8*y+x,"n"))
            break
        allowed="bq" if dx and dy else "rq"
        if distance==1:
            allowed+="k"
            if dx and dy==1:
                allowed+="p"
        cells.append((8*y+x,allowed))
    return tuple(cells)

def sq(name):
    return ord(name[0])-97+8*(int(name[1])-1)

def orient(text,white):
    return text if white else "".join(text[i^56].swapcase() for i in range(64))

def project(feature,move):
    white=feature["side"]=="white"
    flip=0 if white else 56
    view=list(orient(feature["view"],white))
    memory=orient(feature["memory"],white)
    ages=feature["ages"] if white else [feature["ages"][i^56] for i in range(64)]
    a,b=sq(move[:2])^flip,sq(move[2:4])^flip
    piece=view[a]
    if piece not in "PNBRQK":
        raise ValueError("Move source is not a visible own piece")
    view[a]="-"
    if piece=="K" and abs(a-b)==2:
        rook_from,rook_to=(7,5) if b>a else (0,3)
        view[rook_from]="-"
        view[rook_to]="R"
    if piece=="P" and a%8!=b%8 and feature["ep"]==sq(move[2:4]):
        view[b-8]="-"
    view[b]=move[4:].upper() if len(move)==5 else piece
    return "".join(view),memory,ages

def event(board,square,lane):
    for i,compatible in ray(square,lane):
        if board[i]!="-":
            return board[i] in compatible
    return False

def evidence(after,square,lane):
    view,memory,ages=after
    geometry=[]
    history=[]
    hidden=0
    visible_hit=False
    for i,compatible in ray(square,lane):
        symbol=view[i]
        if symbol=="-":
            geometry.append(".")
        elif symbol=="?":
            geometry.append("?")
            hidden+=1
            old=memory[i]
            kind="u" if old=="?" else "a" if old in compatible else "e" if old=="-" else "o"
            age="2" if ages[i]<=2 else "8" if ages[i]<=8 else "+"
            history.append(kind+age if kind!="u" else "u")
        else:
            visible_hit=symbol in compatible
            geometry.append("h" if visible_hit else "b")
            break
    if not hidden:
        return (int(visible_hit),visible_hit,())
    levels=(str(lane), f"{lane}/{square//16}/{min(3,hidden)}", "".join(geometry), ",".join(history))
    level1=levels[1]
    level2=level1+"/"+levels[2]
    return None,visible_hit,(levels[0],level1,level2,level2+"/"+levels[3])

class AttackMap:
    def __init__(self,tables=None):
        self.tables=tables if tables is not None else [defaultdict(lambda:[0,0]) for _ in range(4)]

    def train(self,after,square,truth):
        union=False
        for lane in range(16):
            positive=event(truth,square,lane)
            union |= positive
            known,_,keys=evidence(after,square,lane)
            if known is not None:
                if known!=positive:
                    raise ValueError("Known attack conflicts with the physical position")
                continue
            for tab,key in zip(self.tables,keys,strict=True):
                row=tab[key]
                row[0]+=int(positive)
                row[1]+=1
        return union

    def probabilities(self,after,square):
        safe=[1.,1.]
        certified=True
        visible_any=False
        for lane in range(16):
            known,visible,keys=evidence(after,square,lane)
            visible_any |= visible
            if known==1:
                return (1.,1.,1.),True
            if known==0:
                continue
            certified=False
            hits,total=self.tables[0].get(keys[0],(0,0))
            probability=(hits+1.)/(total+2.)
            values=[]
            for tab,key in zip(self.tables[1:],keys[1:],strict=True):
                hits,total=tab.get(key,(0,0))
                probability=(hits+8*probability)/(total+8.)
                values.append(probability)
            safe[0]*=1.-values[-2]
            safe[1]*=1.-values[-1]
        return (1.-safe[0],1.-safe[1],float(visible_any)),certified

    def dump(self,path):
        with path.open("x") as f:
            json.dump(dict(schema=1,tables=[dict(t) for t in self.tables]),f,separators=(",",":"))

    @classmethod
    def load(cls,path):
        doc=json.loads(path.read_text())
        if doc["schema"]!=1 or len(doc["tables"])!=4:
            raise ValueError("Unknown attack-map checkpoint")
        return cls(doc["tables"])
