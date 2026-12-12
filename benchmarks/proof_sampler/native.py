"""Opt-in contradiction-proof sharing over an unchanged exact parent."""
import ctypes as C
import json


class Proposal:
    def __init__(self,parent,seed,enabled=False,cache_bytes=128*1024**2):
        self.owner=parent;self.lib=lib=parent.lib
        lib.xp_create.argtypes=[C.c_void_p,C.c_ulonglong,C.c_int,C.c_size_t];lib.xp_create.restype=C.c_void_p
        lib.xp_free.argtypes=[C.c_void_p]
        lib.xp_advance.argtypes=[C.c_void_p,C.c_double,C.c_size_t];lib.xp_advance.restype=C.c_longlong
        for name in ('xp_take','xp_state','xp_proofs','xp_removals','xp_partition'):
            fn=getattr(lib,name);fn.argtypes=[C.c_void_p];fn.restype=C.c_char_p
        self.ptr=lib.xp_create(parent.ptr,seed,enabled,cache_bytes)
        if not self.ptr:raise RuntimeError(lib.wb_error().decode())
        parent.borrowers+=1
    def advance(self,seconds,work=None):
        if not self.ptr or not self.owner.ptr:raise RuntimeError('proof sampler is closed')
        return self.owner.checked(self.lib.xp_advance(self.ptr,seconds,C.c_size_t(-1).value if work is None else work))
    def read(self,name):
        if not self.ptr or not self.owner.ptr:raise RuntimeError('proof sampler is closed')
        raw=getattr(self.lib,name)(self.ptr)
        if raw is None:raise RuntimeError(self.lib.wb_error().decode())
        return json.loads(raw) if raw else None
    def state(self):return self.read('xp_state')
    def take(self):return self.read('xp_take')
    def proofs(self):return self.read('xp_proofs')
    def removals(self):return self.read('xp_removals')
    def partition(self):return self.read('xp_partition')
    def close(self):
        if self.ptr:self.lib.xp_free(self.ptr);self.ptr=None;self.owner.borrowers-=1
    def __enter__(self):return self
    def __exit__(self,*_):self.close()
