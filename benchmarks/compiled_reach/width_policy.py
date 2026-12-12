"""Opt-in to 64 sampled search roots only on a complete current private endpoint."""
import time


def install():
    import fow_bounded as runtime
    from benchmarks.misty_catastrophe_shortcircuit import policy
    parent=policy.Controller

    class WiderSearch(parent):
        def __init__(self,*args,**kwargs):
            super().__init__(*args,**kwargs)
            engine=self.strategy._engine
            original=engine.choose_move
            def choose(*args,**kwargs):
                t=runtime.CURRENT
                enum=engine.enumerator
                if (kwargs.get('i_sample_size')==32 and t is not None and enum.uses_rust_state
                        and t.search_deadline-time.monotonic()>=.3):
                    snap=enum.snapshot
                    if (snap is not None and snap.size>64 and snap.coverage in ('exact','retained')
                            and (snap.endpoint,snap.digest)==(t.endpoint,t.digest)
                            and not enum.native.scheduling_stats()[2]):
                        enum.validate(snap)
                        kwargs['i_sample_size']=64
                        self.expanded_request=True
                return original(*args,**kwargs)
            engine.choose_move=choose

        def play(self,*args,**kwargs):
            self.expanded_request=False
            move,row=super().play(*args,**kwargs)
            row['compiledWidth64']=self.expanded_request
            return move,row

    policy.Controller=WiderSearch
