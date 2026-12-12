"""Default-off, bounded root stratification on the unchanged Idle Budget parent."""
from contextlib import contextmanager
import hashlib
import random
import time

from benchmarks.misty_idle_budget.policy import Controller as Parent
from benchmarks.misty_threat_strata.sampling import sample


def stream(seed, snapshot, purpose):
    key=f'threat-strata-v1:{seed}:{snapshot.endpoint}:{snapshot.digest}:{purpose}'
    return random.Random(int.from_bytes(hashlib.sha256(key.encode()).digest(),'big'))


@contextmanager
def root_hook(runtime, strategy, seed, reports):
    engine=strategy._engine;original_choose=engine.choose_move
    prior_choose=vars(engine).get('choose_move');had_choose='choose_move' in vars(engine)
    def choose(*args,**kwargs):
        enum=engine.enumerator;original_sample=enum.sample_root_fens
        prior_sample=vars(enum).get('sample_root_fens');had_sample='sample_root_fens' in vars(enum)
        armed=True
        def roots(*,n,rng,**kw):
            nonlocal armed
            # Preserve the original search stream draw count, including when
            # enabled. Independent deterministic streams own proposal/draws.
            uniform=original_sample(n=n,rng=rng,**kw)
            if not armed:return uniform
            armed=False
            row=dict(enabled=True,applied=False,reason='small or nonstandard support')
            reports.append(row)
            if n!=32 or enum.size<64:return uniform
            turn=runtime.CURRENT;assert turn is not None and turn.enumerator is enum
            snapshot=enum.snapshot;enum.validate(snapshot)
            assert snapshot.endpoint==turn.endpoint and snapshot.digest==turn.digest
            start=time.monotonic()
            if turn.search_deadline-start<1.0:
                row['reason']='one-second search reserve';return uniform
            actions=sorted(m.uci() for m in turn.legal_moves)
            pool=original_sample(n=min(256,enum.size//32*32),rng=stream(seed,snapshot,'pool'))
            # Only <=256 native worlds are materialized. This second uniform
            # permutation never drops a proposal member because |pool| is 32m.
            indices,details=sample(pool,actions,engine.perspective,
                stream(seed,snapshot,'order'),stream(seed,snapshot,'draw'),
                seconds=max(0.,min(.05,start+.05-time.monotonic())))
            enum.validate(snapshot)
            selected=[pool[i] for i in indices]
            row.update(applied=True,completed=details['completed'],
                reason='complete strata' if details['completed'] else 'same-pool timeout fallback',
                endpoint=snapshot.endpoint,digest=snapshot.digest,generation=snapshot.generation,
                retainedWorlds=enum.size,proposalWorlds=len(pool),scoredWorlds=details['scoredWorlds'],
                seconds=time.monotonic()-start,roots=selected,
                poolSha256=hashlib.sha256('\n'.join(pool).encode()).hexdigest(),
                equalMarginalInclusion=True)
            runtime.check()  # Never select a different sample on whole-turn expiry.
            return selected
        enum.sample_root_fens=roots
        try:return original_choose(*args,**kwargs)
        finally:
            if had_sample:enum.sample_root_fens=prior_sample
            else:del enum.sample_root_fens
    engine.choose_move=choose
    try:yield
    finally:
        if had_choose:engine.choose_move=prior_choose
        else:del engine.choose_move


class Controller(Parent):
    def __init__(self,side,seed,stage=None,*,threat_strata=False):
        super().__init__(side,seed,stage)
        self.threat_strata=threat_strata;self.sampling_seed=seed

    def play(self,observations,clock,increment,fixed_iterations=None):
        if not self.threat_strata:
            return super().play(observations,clock,increment,fixed_iterations)
        import fow_bounded as runtime
        reports=[]
        with root_hook(runtime,self.strategy,self.sampling_seed,reports):
            move,row=super().play(observations,clock,increment,fixed_iterations)
        row['threatStrata']=reports
        return move,row
