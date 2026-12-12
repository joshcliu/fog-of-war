"""Supply v5's existing search with verified private-history witnesses during one empty-belief episode."""
from hashlib import sha256
from pathlib import Path
from time import monotonic
import subprocess

import chess
from benchmarks.misty_deadline_contract.adapter import Snapshot
from benchmarks.misty_idle_budget.policy import IdleBudgetEnumerator

BINARY=Path(__file__).resolve().parent/"correctness/bin/history-recover"


class SightingEnumerator(IdleBudgetEnumerator):
    def __init__(self,side,seed):
        super().__init__(side,seed)
        self.seed=seed
        self.views=[];self.own_actions=[]
        self.cold_used=False
        self.carried=[];self.carried_ply=None
        self.published=[];self.recovery_report=None
        self.game_clock=0.;self.turn_start=0.

    def record(self,text,own):
        if self.views:
            self.own_actions.append(own)
        self.views.append(text)

    def append(self,move,obs):
        self.published=[]
        super().append(move,obs)

    @property
    def size(self):
        return self.native.size() or len(self.published)

    def validate(self,snapshot):
        if not self.published or self.native.size():
            return super().validate(snapshot)
        if (snapshot is None or snapshot!=self.snapshot or snapshot.coverage!="full-history" or
            snapshot.endpoint!=len(self.events) or snapshot.digest!=self.digest or
            snapshot.generation!=self.native.stats()[5] or snapshot.size!=len(self.published)):
            raise ValueError("stale full-history recovery")

    def sample_root_fens(self,*,n,rng,**kwargs):
        if self.native.size() or not self.published:
            return super().sample_root_fens(n=n,rng=rng,**kwargs)
        self.validate(self.snapshot)
        return rng.sample([r[0] for r in self.published],min(n,len(self.published)))

    def iter_positions(self):
        if self.native.size() or not self.published:return super().iter_positions()
        self.validate(self.snapshot)
        return iter(r[0] for r in self.published)

    def regenerate(self,report,end):
        now=monotonic()
        if self.carried:
            starts=self.carried;begin=self.carried_ply;guided=False
            if len(self.events)!=begin+2:
                self.carried=[];report["status"]="nonconsecutive private endpoint";return
        elif not self.cold_used:
            starts=[(chess.STARTING_FEN,())];begin=0;guided=True
        else:
            report["status"]="attempt consumed";return
        deadline=min(end,now+(min(4.,self.game_clock/3.) if guided else .5))
        if deadline-now<.08:
            report["status"]="insufficient headroom";self.carried=[];return
        if len(self.views)!=len(self.events)+1 or len(self.own_actions)!=len(self.events):
            raise ValueError("incomplete private transcript")
        if guided:self.cold_used=True
        running=self.views[begin:];actions=self.own_actions[begin:]
        key=int.from_bytes(sha256(f"{self.seed}/{self.digest}".encode()).digest()[:8],"big")
        lines=[*running,*actions,*[fen for fen,_ in starts]]
        for _,history in starts:lines.extend([str(len(history)),*history])
        seconds=deadline-monotonic()-.045
        report.update(mode="cold" if guided else "follow",fromPly=begin,allowedSeconds=deadline-now,
                      startWorlds=len(starts),status="attempted")
        if seconds<=0:
            self.carried=[];report["status"]="preparation deadline";return
        head=f"{int(self.side)} {int(guided)} {seconds} {key} {len(actions)} {len(starts)} 0 -1"
        try:
            completed=subprocess.run([str(BINARY)],input="\n".join([head,*lines])+"\n",capture_output=True,text=True,
                                     timeout=max(.001,deadline-monotonic()-.015),check=True)
        except subprocess.TimeoutExpired:
            self.carried=[];report["status"]="kernel deadline";return
        header,*answers=completed.stdout.splitlines()
        summary=header.split()
        if len(summary)!=12 or len(answers)!=int(summary[8]):raise ValueError("incomplete recovery output")
        report.update(kernelSeconds=float(summary[0]),work=int(summary[1]),depth=int(summary[2]),returned=len(answers))
        endpoints=[];proofs=[]
        for line in answers:
            if monotonic()>=deadline-.008:break
            tokens=line.split();idx=int(tokens[0])
            if not 0<=idx<len(starts):raise ValueError("unknown ancestor")
            fen=" ".join(tokens[1:7]);moves=tokens[7:]
            if len(moves)!=len(actions):raise ValueError("incomplete witness")
            parent,prior=starts[idx]
            board=chess.Board(parent)
            # Only the reversible tail can affect a later threefold repetition. Keep its exact positions.
            tail=int(tokens[5]);history=list(prior) if tail>len(moves) else []
            for i,move in enumerate(moves):
                if actions[i]!="-" and actions[i]!=move:raise ValueError("witness changed own move")
                if len(moves)-i<=tail:history.append(board.fen(en_passant="fen",promoted=True))
                board.push(chess.Move.from_uci(move))
            if board.fen(en_passant="fen",promoted=True)!=fen:raise ValueError("witness endpoint mismatch")
            endpoints.append((fen,tuple(history[-tail:] if tail else ())))
            proofs.append(dict(root=parent,moves=moves,fen=fen))
        if monotonic()>=deadline:
            report["status"]="publication deadline";self.carried=[];return
        if len({r[0] for r in endpoints})!=len(endpoints):raise ValueError("duplicate witnesses")
        self.carried=endpoints;self.carried_ply=len(self.events);self.published=endpoints
        report.update(status="published" if endpoints else "empty",witnesses=proofs)
        if endpoints:
            self.snapshot=Snapshot(len(self.events),self.digest,self.native.stats()[5],len(endpoints),"full-history")
            self.validate(self.snapshot)

    def advance(self,end):
        self.published=[]
        slices=super().advance(end)
        report=dict(mainWorlds=self.native.size(),ordinaryBeliefSeconds=monotonic()-self.turn_start,
                    mode=None,status="main",witnesses=[])
        self.recovery_report=report
        if self.native.size():
            self.carried=[];self.carried_ply=None
            return slices
        started=monotonic()
        if self.rescue_end is not None and self.events:
            # The parent reserves 1s between rescue_end and search_end.
            self.regenerate(report,self.rescue_end+.60)
        report.update(seconds=monotonic()-started,published=len(self.published))
        return slices
