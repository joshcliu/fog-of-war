"""Use the entire completed private pool when it costs at most twice the usual roots."""
import time


def requested(enum, turn, roots, fixed_work, now):
    if fixed_work or roots != 32 or turn is None or not enum.uses_rust_state:
        return roots
    snapshot = enum.snapshot
    if (snapshot is None or snapshot.coverage != "exact" or not 32 < snapshot.size <= 64
            or turn.search_deadline - now < .3 or snapshot.endpoint != turn.endpoint
            or snapshot.digest != turn.digest or enum.native.scheduling_stats()[2]):
        return roots
    enum.validate(snapshot)
    return snapshot.size


def install():
    import fow_bounded as runtime
    from benchmarks.misty_catastrophe_shortcircuit import policy
    parent = policy.Controller

    class Controller(parent):
        def __init__(self, *args, **kwargs):
            super().__init__(*args, **kwargs)
            engine = self.strategy._engine
            original = engine.choose_move
            def choose_move(*args, **kwargs):
                before = kwargs.get("i_sample_size")
                after = requested(engine.enumerator, runtime.CURRENT, before, self.fixed_work, time.monotonic())
                if after != before:
                    kwargs["i_sample_size"] = after
                    self.root_request = dict(original=before, requested=after, endpoint=runtime.CURRENT.endpoint,
                                             digest=runtime.CURRENT.digest)
                return original(*args, **kwargs)
            engine.choose_move = choose_move

        def play(self, observations, clock, increment, fixed_iterations=None):
            self.fixed_work = fixed_iterations is not None
            self.root_request = None
            move, row = super().play(observations, clock, increment, fixed_iterations)
            if self.root_request is not None:
                row["smallPool"] = dict(**self.root_request, visibleRoots=len(set(row["roots"])),
                                        completedIterations=row["iterations"],source=row["source"])
            return move,row

    policy.Controller = Controller
