"""An immutable-frontier borrow; owner must stay alive and unchanged."""
import ctypes as C
import json


class Bridge:
    def __init__(self, frontier, seed):
        self.owner = frontier
        self.lib = lib = frontier.lib
        lib.bs_create.argtypes = [C.c_void_p, C.c_ulonglong]
        lib.bs_create.restype = C.c_void_p
        lib.bs_free.argtypes = [C.c_void_p]
        lib.bs_advance.argtypes = [C.c_void_p, C.c_double, C.c_size_t]
        lib.bs_advance.restype = C.c_longlong
        for name in ('bs_state', 'bs_partition', 'bs_take'):
            f = getattr(lib, name); f.argtypes = [C.c_void_p]; f.restype = C.c_char_p
        self.ptr = lib.bs_create(frontier.ptr, seed)
        if not self.ptr: raise RuntimeError(lib.wb_error().decode())

    def advance(self, seconds, work=None):
        if not self.owner.ptr: raise RuntimeError('bridge owner was closed')
        if work is None: work = C.c_size_t(-1).value
        return self.owner.checked(self.lib.bs_advance(self.ptr, seconds, work))

    def read(self, name):
        if not self.owner.ptr: raise RuntimeError('bridge owner was closed')
        raw = getattr(self.lib, name)(self.ptr)
        if raw is None: raise RuntimeError(self.lib.wb_error().decode())
        return json.loads(raw) if raw else None

    def state(self): return self.read('bs_state')
    def partition(self): return self.read('bs_partition')
    def take(self): return self.read('bs_take')
    def close(self):
        if self.ptr: self.lib.bs_free(self.ptr); self.ptr = None
    def __enter__(self): return self
    def __exit__(self, *_): self.close()
