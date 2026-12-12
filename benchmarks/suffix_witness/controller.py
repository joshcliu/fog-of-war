"""Opt-in current-endpoint recovery; nonempty main beliefs retain their roots."""
import time
from benchmarks.misty_deadline_contract.adapter import LedgerEnumerator,Snapshot
from benchmarks.misty_catastrophe_shortcircuit.policy import Controller as Parent


class RecoveryEnumerator(LedgerEnumerator):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.recovery_seed=(args[1]+100000)%(1<<64)
        self.rescue_end=None;self.idle_report=None
        self.witness=None;self.checkpoint_ply=None;self.calls=0
        self.published=();self.publication_generation=None
        self.expired=None;self.recovery_report=None

    @property
    def size(self):return self.native.size() or len(self.published)

    def append(self,move,obs):
        self.published=();self.publication_generation=None
        super().append(move,obs)
        if self.witness is None:return
        if self.calls>=8 or self.witness.endpoint()>=128:
            self.expired='call-limit' if self.calls>=8 else 'history-limit'
            self.witness=None;return
        try:self.witness.append(*self.events[-1])
        except ValueError as error:
            if str(error)!='witness continuation capacity':raise
            self.expired='continuation-capacity';self.witness=None

    def advance(self,end):
        self.published=();self.publication_generation=None
        slices=super().advance(end);before=self.native.stats()
        extra_started=time.monotonic();extra_slices=0
        checkpoint_seconds=recovery_seconds=0.;attempt=False
        # Preserve the ordinary Idle Budget rescue, reserving its final750ms
        # only when a valid checkpoint task can still be attempted.
        can_recover=self.witness is not None and self.calls<8
        queue_end=self.rescue_end
        if can_recover and queue_end is not None:queue_end=max(time.monotonic(),queue_end-.75)
        while (queue_end is not None and not self.native.size() and not self.native.finished()
               and time.monotonic()<queue_end):
            slices.extend(super().advance(min(queue_end,time.monotonic()+.005)));extra_slices+=1
        if self.native.size():
            stats=self.native.stats()
            if (stats[3] and not stats[4] and self.checkpoint_ply!=len(self.events)
                    and self.rescue_end is not None and self.rescue_end-time.monotonic()>=.50):
                started=time.monotonic()
                self.witness=self.native.fork_exact_witness(self.recovery_seed)
                self.checkpoint_ply=len(self.events);self.expired=None
                checkpoint_seconds=time.monotonic()-started
        elif can_recover and self.rescue_end is not None and time.monotonic()<self.rescue_end:
            started=time.monotonic();deadline=min(self.rescue_end,started+.75)
            self.calls+=1;attempt=True
            while time.monotonic()<deadline and not self.witness.finished() and self.witness.size()<32:
                self.witness.advance(max(0.,min(.005,deadline-time.monotonic())),4096)
            self.published=tuple(self.witness.witnesses())
            recovery_seconds=time.monotonic()-started
            assert self.witness.endpoint()==len(self.events)-self.checkpoint_ply
            if self.published:
                stats=self.native.stats();self.publication_generation=stats[5]
                self.snapshot=Snapshot(len(self.events),self.digest,stats[5],len(self.published),'witness')
        self.idle_report=dict(initialWorlds=before[1],initialComplete=before[3],extraSlices=extra_slices,
            extraSeconds=time.monotonic()-extra_started, recovered=before[1]==0 and self.size>0,
            finalWorlds=self.size,finalComplete=self.native.finished(),searchReserveSeconds=1.)
        self.recovery_report=dict(enabled=True,attempted=attempt,calls=self.calls,
            checkpointPly=self.checkpoint_ply,checkpointSeconds=checkpoint_seconds,
            recoverySeconds=recovery_seconds,expired=self.expired,mainWorlds=self.native.size(),
            witnessWorlds=len(self.published),usingWitnesses=bool(self.published) and not self.native.size(),
            witnesses=self.published,maximumCalls=8,maximumRecoverySeconds=.75)
        return slices

    def validate(self,snapshot):
        if not self.published or self.native.size():return super().validate(snapshot)
        if (snapshot!=self.snapshot or snapshot.endpoint!=len(self.events) or snapshot.digest!=self.digest
                or snapshot.generation!=self.native.stats()[5] or snapshot.generation!=self.publication_generation
                or snapshot.size!=len(self.published) or snapshot.coverage!='witness'):
            raise ValueError('stale reconstructed belief snapshot')

    def sample_root_fens(self,*,n,rng,**kwargs):
        if self.native.size():return super().sample_root_fens(n=n,rng=rng,**kwargs)
        self.validate(self.snapshot)
        return rng.sample([w[0] for w in self.published],min(n,len(self.published)))

    def iter_positions(self):
        if self.native.size():return super().iter_positions()
        self.validate(self.snapshot);return iter(w[0] for w in self.published)


class Controller(Parent):
    def __init__(self,side,seed,stage=None,*,enabled=False):
        super().__init__(side,seed,stage,catastrophe_shortcircuit=True)
        self.recovery_enabled=enabled
        if enabled:
            self.enum=RecoveryEnumerator(side,seed)
            self.strategy._engine.enumerator=self.enum

    def play(self,observations,clock,increment,fixed_iterations=None):
        move,row=super().play(observations,clock,increment,fixed_iterations)
        if self.recovery_enabled:
            row['streamingRecovery']=self.enum.recovery_report
            row['mainCurrentWorlds']=row['currentWorlds']
            row['currentWorlds']=self.enum.size
        else:row['streamingRecovery']=dict(enabled=False)
        return move,row
