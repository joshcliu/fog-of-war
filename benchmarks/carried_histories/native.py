"""Completed trajectory retention; approximate cloud is separate from exact P."""
import ctypes as C
import json
import math


class Bank:
    def __init__(self, parent, seed, capacity=None):
        self.owner=parent;self.lib=lib=parent.lib
        lib.cb_create.argtypes=[C.c_void_p,C.c_ulonglong,C.c_size_t];lib.cb_create.restype=C.c_void_p
        lib.cb_free.argtypes=[C.c_void_p]
        lib.cb_add.argtypes=[C.c_void_p,C.c_char_p,C.c_char_p,C.c_size_t,C.c_double,C.c_int]
        lib.cb_advance.argtypes=[C.c_void_p,C.c_double,C.c_size_t];lib.cb_advance.restype=C.c_longlong
        lib.cb_grant.argtypes=[C.c_void_p,C.c_size_t];lib.cb_compact.argtypes=[C.c_void_p]
        for name in ('cb_state','cb_snapshot','cb_take'):
            f=getattr(lib,name);f.argtypes=[C.c_void_p];f.restype=C.c_char_p
        self.ptr=lib.cb_create(parent.ptr,seed,capacity if capacity is not None else C.c_size_t(-1).value)
        if not self.ptr:raise RuntimeError(lib.wb_error().decode())
        parent.borrowers+=1

    def add(self, row):
        weight=row['globalLogWeight'];positive=weight is not None
        if positive and not math.isfinite(weight):raise ValueError('nonfinite importance weight')
        return bool(self.owner.checked(self.lib.cb_add(self.ptr,row['fen'].encode(),row['repetitions'].encode(),
                                                       row['targetDepth'],weight if positive else 0.,positive)))

    def advance(self, seconds, work=None):
        return self.owner.checked(self.lib.cb_advance(self.ptr,seconds,C.c_size_t(-1).value if work is None else work))

    def read(self, name):
        raw=getattr(self.lib,name)(self.ptr)
        if raw is None:raise RuntimeError(self.lib.wb_error().decode())
        return json.loads(raw) if raw else None

    def state(self):return self.read('cb_state')
    def snapshot(self):return self.read('cb_snapshot')
    def take(self):return self.read('cb_take')
    def grant(self, capacity):self.owner.checked(self.lib.cb_grant(self.ptr,capacity))
    def compact(self):self.owner.checked(self.lib.cb_compact(self.ptr))
    def close(self):
        if self.ptr:self.lib.cb_free(self.ptr);self.ptr=None;self.owner.borrowers-=1
    def __enter__(self):return self
    def __exit__(self,*_):self.close()


def project(rows, endpoint, trials):
    """Global unnormalized measure, preserving zeros in the denominator.

    The pending bound describes only this empirical cloud, not its distance
    from the true posterior. All current rows have the same target endpoint.
    """
    if not rows:return dict(boards={},scale=None,current=0.,pending=0.,estimateMass=0.,ess=0.,complete=True,trials=trials)
    assert trials>=len(rows) and len({r['id'] for r in rows})==len(rows)
    scale=max(r['globalLogWeight'] for r in rows)
    boards={};current=0.;pending=0.;square=0.
    for row in rows:
        assert row['depth']<=endpoint
        w=math.exp(row['globalLogWeight']-scale)
        if row['depth']!=endpoint:pending+=w;continue
        boards[row['fen']]=boards.get(row['fen'],0.)+w
        current+=w;square+=w*w
    return dict(boards=boards,scale=scale,current=current,pending=pending,
                estimateMass=math.exp(scale)*current/trials if trials else 0.,
                ess=current*current/square if square else 0.,
                complete=all(r['depth']==endpoint for r in rows),trials=trials)
