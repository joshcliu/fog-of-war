"""Explicit --bounded candidate; otherwise delegates to the unchanged bridge."""
import argparse
from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]


def configure(stockfish):
    from benchmarks.misty_fog_rules.repair import install_rules
    install_rules()
    for key in list(os.environ):
        if key.startswith(('FOW_','PYTHON_ENGINE_')): del os.environ[key]
    os.environ.update(FOW_REQUIRE_RUST='1',FOW_STOCKFISH=str(stockfish),RAYON_NUM_THREADS='4',
        OPENBLAS_NUM_THREADS='1',MALLOC_ARENA_MAX='2',
        PYTHON_ENGINE_STOCKFISH_TIME_CAP_SECONDS='0.05',PYTHON_ENGINE_STOCKFISH_SLACK_SECONDS='0.05')


@dataclass(frozen=True)
class Snapshot:
    endpoint:int
    digest:str
    generation:int
    size:int
    coverage:str


class LedgerEnumerator:
    def __init__(self,side,seed,initial_fens=None,capacity=262144):
        import chess,fow_rust
        self.side=side
        self.native=fow_rust.BoundedBelief(initial_fens or [chess.STARTING_FEN],side,capacity,seed)
        self.events=[];self.digest=hashlib.sha256(b'uci-misty-v5').hexdigest()
        self.snapshot=None
        self.downsample_count=0
        self.last_raw_count=0;self.last_pre_cap_count=0;self.last_was_downsampled=False

    @property
    def size(self):return self.native.size()
    @property
    def uses_rust_state(self):return True

    def append(self,move,obs):
        from fow_chess.p_enum.enumerator import _obs_piece_bitmasks
        w,b=_obs_piece_bitmasks(obs)
        mv=(move.from_square,move.to_square,move.promotion or 0) if move else (0,0,0)
        event=(move is not None,mv,int(obs.visibility_mask),[*w,*b],
            -1 if obs.own_capture_square is None else int(obs.own_capture_square),
            -1 if obs.opp_capture_landing_square is None else int(obs.opp_capture_landing_square))
        self.native.append(*event)
        self.events.append(event)
        self.digest=hashlib.sha256(bytes.fromhex(self.digest)+json.dumps(event,separators=(',',':')).encode()).hexdigest()
        self.snapshot=None

    def update_own_move(self,move,observation):self.append(move,observation)
    def update_opp_move(self,observation):self.append(None,observation)

    def advance(self,end):
        slices=[]
        while not self.native.finished() and time.monotonic()<end:
            start=time.monotonic();left=max(0.,end-start)
            n=self.native.advance(min(.005,left),4096)
            slices.append(dict(seconds=time.monotonic()-start,allowance=min(.005,left),steps=n))
        s=self.native.stats()
        self.last_raw_count=s[7];self.last_pre_cap_count=s[1];self.last_was_downsampled=s[4]
        self.snapshot=Snapshot(len(self.events),self.digest,s[5],self.size,
            'exact' if s[3] and not s[4] else 'retained' if s[3] else 'partial')
        return slices

    def validate(self,snapshot):
        if (snapshot != self.snapshot or snapshot.endpoint != len(self.events) or snapshot.digest != self.digest
                or snapshot.generation != self.native.stats()[5] or snapshot.size != self.native.size()):
            raise ValueError('stale or changed belief snapshot')

    def sample_root_fens(self,*,n,rng,**kw):
        if self.snapshot is None:raise ValueError('unpublished belief')
        self.validate(self.snapshot)
        return self.native.get_by_index(rng.sample(range(self.size),min(n,self.size)))

    def iter_positions(self):return iter(self.native.get_by_index(list(range(self.size))))
    @property
    def positions(self):return frozenset(self.iter_positions())


class Controller:
    def __init__(self,side,seed,stage=None):
        from benchmarks.misty_bridge.adapter import PrivateHistory
        from fow_chess.engine_profile import PROFILES
        from fow_chess.rust_health import require
        stage=stage or (lambda *_:None)
        stage('imports')
        import fow_bounded
        fow_bounded.ENABLE_KING_GUARD=True
        fow_bounded.ENABLE_DEADLINE_CONTRACT=True
        fow_bounded.STARTUP_STAGE=stage
        require(strict=True);stage('rust_health')
        self.strategy=PROFILES['v1.6'].build_strategy(seed=seed,time_budget_seconds=5.,p_max_size=262144,capture_telemetry=False)
        stage('strategy_construct')
        # Shared 13-second startup allowance leaves two seconds under the
        # unchanged official 15-second initialization limit. It never applies
        # to in-game evaluator restarts, which retain the active turn deadline.
        fow_bounded.INITIALIZATION_END = time.monotonic()+13.
        try:
            self.strategy.reset(side);stage('reset_stockfish_ready')
        finally:
            fow_bounded.INITIALIZATION_END = None
        fow_bounded.STARTUP_STAGE=lambda name:None
        self.enum=LedgerEnumerator(side,seed)
        self.strategy._engine.enumerator=self.enum
        self.strategy._clock_time_enabled=False
        self.strategy._engine._stockfish._cache_size=4096
        self.history=PrivateHistory(side);self.side=side;self.own=None
        self.decision=None

    def accept(self,observations):
        import chess
        for text in observations:
            obs=self.history.accept(text)
            if self.history.ply==0:continue
            mover=chess.WHITE if self.history.ply%2 else chess.BLACK
            if mover==self.side:
                if self.own is None:raise ValueError('missing own FIFO action')
                self.strategy.observe_own_move(self.own,obs);self.own=None
            else:self.strategy.observe_opp_move(obs)

    def play(self,observations,clock,increment,fixed_iterations=None):
        import chess
        import fow_bounded as runtime
        from fow_chess.selfplay import PerspectiveView
        from benchmarks.misty_bridge.adapter import decode
        start=time.monotonic();allowance=runtime.budget(clock,increment)
        reserve=min(.15,.10*allowance)
        final=start+max(0.,allowance-.01)
        search_end=start+max(0.,allowance-reserve)
        self.decision=None
        self.accept(observations)
        legal=self.history.legal_moves()
        if not legal:return None,dict(terminal=True,ply=self.history.ply)
        # An emergency is intentionally simple, current, and explicitly labelled.
        chosen=min(legal,key=lambda m:m.uci());source='emergency';error=None
        slices=self.enum.advance(min(search_end,start+min(1.,.30*allowance)))
        belief_seconds=time.monotonic()-start
        visible,pieces=decode(self.history.current)
        view=PerspectiveView(self.side,legal,visible,pieces,max(0,int(clock*1000)),int(increment*1000))
        with runtime.Turn(final,search_end,len(self.enum.events),self.enum.digest) as turn:
            turn.legal_moves=tuple(legal)
            turn.enumerator=self.enum
            turn.perspective=self.side
            turn.private_king=next((sq for sq,piece in pieces.items()
                if piece==chess.Piece(chess.KING,self.side)),None)
            try:
                runtime.check()
                if self.enum.size:
                    sf=self.strategy._engine._stockfish
                    if sf._engine.p.poll() is not None:
                        # At most one repair next turn, charged to this clock.
                        sf._restart_engine()
                    self.strategy.set_time_budget(max(0.,search_end-time.monotonic()))
                    if fixed_iterations is not None:self.strategy._iterations=fixed_iterations
                    proposed=self.strategy.pick_move(view)
                    turn.phase='commit';runtime.check()
                    if pieces.get(proposed.from_square)==chess.Piece(chess.KING,self.side):
                        home=0 if self.side else 56
                        if proposed.from_square==home+4 and proposed.to_square in (home,home+7):
                            proposed=chess.Move(home+4,home+(2 if proposed.to_square==home else 6))
                    proposed=runtime.finish_king_guard(proposed)
                    if proposed not in legal:raise ValueError('searched move outside private legal set')
                    chosen=proposed;source='book' if self.strategy.last_policy_action and self.strategy.last_policy_action.endswith(':pre') else 'search'
                    # Atomic immutable publication only after the commit layer.
                    self.decision=(self.enum.snapshot,chosen.uci())
            except runtime.BudgetExpired as exc:
                error=str(exc)
                retained=runtime.retained_move()
                if retained is not None:
                    chosen=retained;source='search_checkpoint'
                    self.decision=(self.enum.snapshot,chosen.uci())
            except ValueError as exc:
                from benchmarks.misty_fog_rules.repair import discard_invalid_search
                discard_invalid_search(self.strategy._engine, exc)
                # The known invalid tree is unusable, including any checkpoint.
                turn.completed_move = None
                turn.solution = None
                chosen = min(legal, key=lambda m: m.uci())
                source = 'emergency'
                error = 'search integrity: ' + str(exc)
                print(error + '; current legal emergency; tree discarded', file=sys.stderr, flush=True)
            if turn.interrupted:
                # A partially expanded tree cannot be carried into a later solve.
                self.strategy._engine._prev_root_ids=None
            sol=self.strategy._engine.last_solution if source in ('search','search_checkpoint') else None
            stats=self.enum.native.stats();scheduling=self.enum.native.scheduling_stats()
            row=dict(move=chosen.uci(),ply=self.history.ply,decisionSeconds=time.monotonic()-start,
                beliefSeconds=belief_seconds,inputClockSeconds=clock,budgetSeconds=allowance,
                endpoint=len(self.enum.events),digest=self.enum.digest,snapshot=self.enum.snapshot.__dict__,
                inputWorlds=stats[0],currentWorlds=stats[1],cursorDepth=stats[2],enumerationComplete=stats[3],
                batchStats=self.enum.native.batch_stats(),schedulerServices=scheduling[0],oldestServices=scheduling[1],droppedContinuations=scheduling[2],
                truncated=stats[4],transitions=stats[6],completedEndpoints=stats[7],source=source,error=error,
                searchInterrupted=turn.interrupted,completedPolicyRetained=turn.interrupted and sol is not None,
                iterations=sol.iterations if sol else 0,treeNodes=sol.total_tree_nodes if sol else 0,
                roots=self.strategy._engine.last_root_fens if sol else [],commits=turn.commits,
                guards=turn.guards,guardIncomplete=any(not g['completed'] for g in turn.guards),
                uci=dict(pid=self.strategy._engine._stockfish._engine.p.pid,
                    restarts=self.strategy._engine._stockfish.restart_count,
                    stops=self.strategy._engine._stockfish._engine.p.stdout.stops,
                    drains=self.strategy._engine._stockfish._engine.p.stdout.drains,
                    pending=self.strategy._engine._stockfish._engine.p.stdout.pending,
                    hardKills=self.strategy._engine._stockfish._engine.p.stdout.hard_kills),
                kingGuard=turn.king_guard,
                retainedCommitStage=turn.completed_move.stage if turn.completed_move else None,
                retainedCommitUsed=source=='search_checkpoint',
                policyAction=self.strategy.last_policy_action,slices=slices,
                virtualBytes=int(Path('/proc/self/statm').read_text().split()[0])*os.sysconf('SC_PAGE_SIZE'))
        self.own=chosen
        return chosen,row

    def close(self):self.strategy.close()


def main():
    start=time.monotonic()
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--deadline-contract',action='store_true');p.add_argument('--king-guard',action='store_true');p.add_argument('--bounded',action='store_true');p.add_argument('--seed',type=int,required=True)
    p.add_argument('--stockfish',type=Path,required=True);p.add_argument('--metrics',type=Path,required=True)
    a=p.parse_args()
    if not a.deadline_contract:
        os.execv(sys.executable,[sys.executable,str(ROOT/'benchmarks/misty_king_guard/adapter.py'),*sys.argv[1:]])
    if not a.bounded or not a.king_guard:raise ValueError('--deadline-contract requires --bounded --king-guard')
    configure(a.stockfish.resolve())
    import fow_bounded as runtime
    runtime.ENABLE_KING_GUARD=True
    a.metrics.parent.mkdir(parents=True,exist_ok=True)
    with a.metrics.with_suffix('.startup.jsonl').open('x') as startup:
        def stage(name):
            startup.write(json.dumps(dict(stage=name,seconds=time.monotonic()-start))+'\n');startup.flush()
        stage('arguments')
        if sys.stdin.readline().strip()!='fow':raise ValueError('expected fow')
        color,base,inc=sys.stdin.readline().split();stage('handshake')
        c=Controller(color=='w',a.seed,stage)
        with a.metrics.open('x') as metrics:
            stage('ready');print('ready',flush=True);pending=[]
            try:
                for line in sys.stdin:
                    text=line.strip()
                    if len(text)==64 and set(text)<=set('?-PNBRQKpnbrqk'):
                        pending.append(text);continue
                    move,row=c.play(pending,float(text),float(inc));pending.clear()
                    metrics.write(json.dumps(row)+'\n');metrics.flush()
                    if move is None:raise RuntimeError('terminal state received a move prompt')
                    print('move '+move.uci(),flush=True)
            finally:c.close()


if __name__=='__main__':main()
