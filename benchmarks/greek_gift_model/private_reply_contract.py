"""Independently check both native proposals on the player's visible board and legal menu."""
import json
from math import exp, fsum, log
import subprocess

from benchmarks.greek_gift_model.prepared_positions import ROOT, bank, inspect, read
from benchmarks.public_policy.private_stream import Stream


def square(s):
    return ord(s[0])-ord("a")+8*(int(s[1])-1)


def normalize(a):
    mass=fsum(a)
    return [p/mass for p in a]


def proposals(side, view, menu, head, odds):
    flip = 56 if side=="black" else 0
    alphabet = head["alphabet"]
    board = "".join(view[i^flip].swapcase() if flip else view[i] for i in range(64))
    endpoint, local, captures = [], [], []
    for action in menu:
        src, dst = square(action[:2])^flip, square(action[2:4])^flip
        endpoint.append(odds[src+64*dst])
        mover = alphabet.index(board[src])
        captures.append(board[dst].islower() or (board[src]=="P" and src%8!=dst%8))
        score = log(endpoint[-1])
        for anchor, center in enumerate((src,dst)):
            x, y = center%8, center//8
            for j in range(9):
                i, k = x+j%3-1, y+j//3-1
                c = board[8*k+i] if 0<=i<8 and 0<=k<8 else "#"
                score += head["weights"][((2*mover+anchor)*9+j)*15+alphabet.index(c)]
        local.append(score)
    def floor(a):
        return [.95*v+.05/len(a) for v in normalize(a)]
    capture = floor(endpoint)
    capmass = sum(p for p,hit in zip(capture,captures) if hit)
    if capmass:
        capture = [.5*p+.5*(p/capmass if hit else 0.) for p,hit in zip(capture,captures)]
    learned = floor([exp(s-max(local)) for s in local])
    def top_four(a):
        best=sorted(range(len(menu)),key=lambda i:(-a[i],menu[i]))[:4]
        return normalize([v if i in best else 0. for i,v in enumerate(a)])
    return capture,top_four(capture),learned,top_four(learned)


def menus(p):
    cases = read(ROOT/p["inputs"])
    unique = {}
    for c in cases:
        stream=Stream(c["side"])
        for step in c["steps"]:
            for view in step["views"]:
                current=stream.observe(view,180.)
            key=c["side"],view,tuple(sorted(current["legal"]))
            unique[key]=None
            if "own" in step:
                stream.record(step["own"])
    ref=bank.matches.referee
    twins=[]
    for hidden in ("g8f6","e7e6"):
        b=ref.FowBoard()
        for move in ("d2d4","d7d5","c1f4",hidden):
            b.push_uci(move)
        twins.append((ref.observation(b,True),tuple(sorted(m.uci() for m in b.legal_moves))))
    assert twins[0]==twins[1]
    unique["white",*twins[0]]=None
    # Both colors, invisible squares, legal en passant and underpromotion aliases.
    for fen in ("4k3/3p4/8/4P3/8/8/8/4K3 b - - 0 1","4k3/P7/8/8/8/8/8/4K3 w - - 0 1"):
        b=ref.FowBoard(fen)
        if not b.turn:
            b.push_uci("d7d5")
        unique["white",ref.observation(b,True),tuple(sorted(m.uci() for m in b.legal_moves))]=None
    return list(unique)


def check_scorer(p, probe):
    head,odds=read(ROOT/p["head"]),read(ROOT/p["odds"])
    samples=menus(p)
    data="".join(" ".join([side[0],view,*menu])+"\n" for side,view,menu in samples)
    lines=subprocess.run([probe],input=data,capture_output=True,text=True,check=True,timeout=30).stdout.splitlines()
    assert len(lines)==len(samples)*4
    worst=0.
    for i,(side,view,menu) in enumerate(samples):
        for line,expected in zip(lines[4*i:4*i+4],proposals(side,view,menu,head,odds),strict=True):
            actual=json.loads(line)
            err=max(abs(a-b) for a,b in zip(actual,expected,strict=True))
            assert err<1e-10,(side,menu,err)
            worst=max(worst,err)
    return dict(menus=len(samples),hiddenReplyTwins=True,maxError=worst)


def check_behavior(p, side, pristine, variant):
    case=next(c for c in read(ROOT/p["inputs"]) if c["side"]==side and c["turn"]==5)
    seed=p["probeSeed"]+int(side=="black")
    def trial(binary, mode):
        return inspect(p,case,binary,seed,24,{"FOGITOS_REPLY_EXPANSION":mode})
    native=trial(pristine,"off")
    dormant=trial(variant,"off")
    for a,b in zip(native,dormant,strict=True):
        assert all(a[k]==b[k] for k in ("choice","strategy","positions","iterations","rootWorlds","expansions"))
        assert "guidedReplyDraws" not in b
    result={}
    for mode in ("capture","learned"):
        active=trial(variant,mode)
        draws=sum(r.get("guidedReplyDraws",0) for r in active)
        added=sum(r.get("guidedReplyExpansions",0) for r in active)
        assert draws>=added>0,(mode,side,draws,added)
        result[mode]=dict(draws=draws,expanded=added)
    return dict(side=side,defaultParity=True,modes=result)
