"""Private-only inference and worker protocol. This module receives no true positions."""
from collections import deque
from dataclasses import dataclass
import hashlib
import json
import os
import subprocess
import time

import numpy as np
import torch

TURNS = (3, 6, 10, 16, 24)


def draw_seed(key, side, turn):
    raw=f"v11-posterior-replay-v1/{key}/{side}/{turn}".encode()
    return int.from_bytes(hashlib.sha256(raw).digest()[:8],"big")


@dataclass(frozen=True)
class Event:
    op: str
    value: str
    bank: float = 0.
    turn: int = 0
    draw: int | None = None
    ply: int = 0


def private_events(frames, own_moves, side, key, max_turn):
    """Accept rows of ONLY (observed POV, private clock) and our action by ply."""
    events=[]
    color_bit=int(side=="black")
    for i,(view,bank) in enumerate(frames):
        decision=i%2==color_bit
        turn=1+i//2 if decision else 0
        if decision and (i not in own_moves or turn>max_turn):
            break
        if not decision and i+1==len(frames):
            break
        if i and not decision:
            events.append(Event("M", own_moves[i-1]))
        # Both reports since our last move reach the native bot in its next request.
        # The clock after our move is the same until our next decision.
        events.append(Event("O",view,bank,turn,draw_seed(key,side,turn) if turn in TURNS else None,i))
        if turn==max_turn:
            break
    return events


class Policy:
    def __init__(self,model,corpus,identity):
        self.model=model
        self.corpus=corpus
        self.identity=identity

    @torch.inference_mode()
    def score(self,batch,history,previous,black):
        if not batch:
            return [],0.
        then=time.perf_counter()
        n=len(batch)
        width=max(len(p[2]) for p in batch)
        x=np.full((n,9,64),self.corpus.EMPTY_HISTORY,np.uint8)
        moves=np.zeros((n,width),np.int64)
        prior=np.zeros((n,width),np.float32)
        legal=np.zeros((n,width),bool)
        past=[self.corpus.encode_view(view,black) for view in reversed(history)]
        prev=self.corpus.move_id(previous,black) if previous else 32767
        for j,(_,view,actions,weights) in enumerate(batch):
            x[j,0]=self.corpus.encode_view(view,black)
            if past: x[j,1:1+len(past)]=past
            size=len(actions)
            moves[j,:size]=[self.corpus.move_id(m,black) for m in actions]
            prior[j,:size]=weights
            legal[j,:size]=True
            if len(set(actions))!=size or abs(sum(weights)-1)>1e-4 or min(weights)<0:
                raise RuntimeError("Invalid frozen legal-action distribution")
        probs=self.model(torch.from_numpy(x),torch.full((n,),prev),torch.from_numpy(moves),
                         torch.from_numpy(prior),torch.from_numpy(legal)).numpy()
        expected=.9*prior+.1*legal/legal.sum(-1,keepdims=True)
        if self.identity and np.max(np.abs(expected-probs))>2.e-7:
            raise RuntimeError("Zero-correction policy does not reproduce frozen distribution")
        if not np.isfinite(probs).all() or np.max(np.abs(probs.sum(1)-1))>2.e-5 or np.any(probs[~legal]!=0):
            raise RuntimeError("Model probability integrity failure")
        lines=[]
        for j,(idx,_,actions,_) in enumerate(batch):
            lines.append(str(idx)+" "+" ".join(format(p,'.9g') for p in probs[j,:len(actions)]))
        return lines,time.perf_counter()-then


def parse_board(line, arm):
    fields=line.rstrip("\n").split("\t")
    if len(fields)!=(5 if arm else 4):
        raise RuntimeError("Invalid native board row: "+str(fields))
    fen,square,unsafe,legal=fields[:4]
    unsafe=[] if unsafe=="-" else unsafe.split(",")
    legal=[] if legal=="-" else legal.split(",")
    if not legal or len(set(legal))!=len(legal) or not set(unsafe)<=set(legal):
        raise RuntimeError("Native action set inconsistent")
    result={"fen":fen,"king":int(square),"unsafe":unsafe,"legal":legal}
    if arm:
        result["mass"]=float(fields[4])
    return result


def private_replay(exe,release,side,seed,events,policy):
    p=subprocess.Popen([str(exe),str(release),side[0],str(seed)],stdin=subprocess.PIPE,
                       stdout=subprocess.PIPE,text=True,env={**os.environ,"FOW_CASTLE_NO_PV":"1","FOW_EVAL_COMMAND":"evalmoves"})
    def read():
        line=p.stdout.readline()
        if not line:
            raise RuntimeError(f"Unexpected native EOF (status {p.poll()})")
        return line.rstrip("\n")
    def send(line):
        p.stdin.write(line+"\n");p.stdin.flush()
    history=deque(maxlen=8);previous=None; samples=[]; updates=[]
    largest=0.
    try:
        if read()!="READY":
            raise RuntimeError("Native not ready")
        for event in events:
            if event.op=="M":
                previous=event.value;send("M "+previous)
                if read()!="OK":
                    raise RuntimeError("Failed to replay own action")
                continue
            send(f"O {event.value} {event.bank:.9f} {event.draw if event.draw is not None else '-'}")
            packed={}
            if event.draw is not None:
                label,count=read().split()
                if label!="BATCH" or not 0<=int(count)<=64:
                    raise RuntimeError("Invalid refinement request")
                batch=[]
                for _ in range(int(count)):
                    idx,view,*tokens=read().split()
                    actions=[];prior=[]
                    for item in tokens:
                        m,q=item.split(":")
                        actions.append(m);prior.append(float(q))
                    batch.append((int(idx),view,actions,prior))
                if len({row[0] for row in batch})!=len(batch):
                    raise RuntimeError("Duplicate parent ID")
                # The mover is the opposite color. History contains earlier observer
                # decision views only; append the newly arrived one AFTER inference.
                lines,took=policy.score(batch,history,previous,black=side=="white")
                if lines:
                    p.stdin.write("\n".join(lines)+"\n");p.stdin.flush()
                largest=max(largest,took)
                for arm in ("stock","learned"):
                    label,name,n=read().split()
                    if (label,name)!=("ARM",arm) or not 0<=int(n)<=128:
                        raise RuntimeError("Unexpected 128-root draw")
                    boards=[parse_board(read(),True) for _ in range(int(n))]
                    if boards:
                        m=np.array([b["mass"] for b in boards])
                        if not np.isfinite(m).all() or not np.all(m>0) or abs(sum(m)-1)>1.e-5:
                            raise RuntimeError("Invalid represented root mass")
                        if len({b["fen"] for b in boards})!=len(boards):
                            raise RuntimeError("Duplicate exact root")
                    packed[arm]=boards
            label,data=read().split(" ",1)
            if label!="DONE":
                raise RuntimeError("Missing native observation receipt")
            diag=json.loads(data)
            updates.append({"ply":event.ply,**diag})
            if event.draw is not None:
                if len(lines)!=int(diag["rescored"]) or bool(packed["stock"])!=bool(diag["available"]) or bool(packed["learned"])!=bool(diag["available"]):
                    raise RuntimeError("Native update vs root receipt differs")
                samples.append({"turn":event.turn,"ply":event.ply,"draw":event.draw,
                                "kernelWallSeconds":took,"stats":diag,**packed})
            if event.turn:
                history.append(event.value)
        p.stdin.close()
        if p.wait(timeout=30):
            raise RuntimeError("Native failed on close")
    except BaseException:
        p.kill();p.wait();raise
    return {"samples":samples,"updates":updates,"maxKernelWallSeconds":largest}
