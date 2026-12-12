"""Explicit research wrapper; never imported by the selected playing bot."""
import ctypes as C
import json
import math


class Native:
    def __init__(self, library, fen, side, model=0, odds=None, head=None,
                 repetitions='', mass=1., capacity=262144):
        self.lib = lib = C.CDLL(str(library))
        lib.wb_error.restype = C.c_char_p
        lib.wb_create.restype = C.c_void_p
        lib.wb_create.argtypes = [C.c_char_p,C.c_char_p,C.c_double,C.c_int,C.c_int,C.c_size_t,
                                 C.POINTER(C.c_double),C.POINTER(C.c_double)]
        lib.wb_free.argtypes = [C.c_void_p]
        lib.wb_pending.argtypes = [C.c_void_p];lib.wb_pending.restype=C.c_size_t
        lib.wb_append.argtypes = [C.c_void_p,C.c_char_p,C.c_char_p,C.c_int]
        lib.wb_advance.argtypes = [C.c_void_p,C.c_double,C.c_size_t,C.c_int]
        lib.wb_advance.restype = C.c_longlong
        lib.wb_compact.argtypes = [C.c_void_p]
        lib.wb_add_seed.argtypes = [C.c_void_p,C.c_char_p,C.c_char_p,C.c_double]
        for name in ('wb_snapshot','wb_stats'):
            fn=getattr(lib,name);fn.argtypes=[C.c_void_p];fn.restype=C.c_char_p
        logits = [math.log(x) for x in json.loads(odds.read_text())] if model else [0.]*4096
        weights = json.loads(head.read_text())['weights'] if model else [0.]*1620
        assert len(logits)==4096 and len(weights)==1620
        self.ptr=lib.wb_create(fen.encode(),repetitions.encode(),mass,side,model,capacity,
                               (C.c_double*4096)(*logits),(C.c_double*1620)(*weights))
        if not self.ptr:raise RuntimeError(lib.wb_error().decode())

    def checked(self, code):
        if code<0:raise RuntimeError(self.lib.wb_error().decode())
        return code

    def append(self, view, own='', continued=True):
        self.checked(self.lib.wb_append(self.ptr,view.encode(),own.encode(),continued))

    def advance(self, seconds=1., work=None, schedule=2):
        # Production service is clock-limited. A work count is only an optional
        # diagnostic control for exercising every interruption boundary.
        if work is None:work=C.c_size_t(-1).value
        return self.checked(self.lib.wb_advance(self.ptr,seconds,work,schedule))

    def snapshot(self):
        rows={}
        for line in self.lib.wb_snapshot(self.ptr).decode().splitlines():
            fen,mass,reps=line.split('\t');key=(fen,reps)
            assert key not in rows
            rows[key]=float(mass)
        return rows

    def stats(self):
        v=self.lib.wb_stats(self.ptr).decode().split()
        return dict(zip(('events','states','pending','current','transitions','merges','batches',
                         'mass','logEvidence','compactions'),
                        [int(x) for x in v[:7]]+[float(x) for x in v[7:9]]+[int(v[9])]))

    def compact(self):self.checked(self.lib.wb_compact(self.ptr))

    def pending(self):return self.lib.wb_pending(self.ptr)

    def add_seed(self, fen, mass, repetitions=''):
        self.checked(self.lib.wb_add_seed(self.ptr,fen.encode(),repetitions.encode(),mass))

    def close(self):
        if self.ptr:self.lib.wb_free(self.ptr);self.ptr=None

    def __enter__(self):return self
    def __exit__(self,*_):self.close()
