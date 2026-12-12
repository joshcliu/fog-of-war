"""Persistent completion API. Parent seed/model replacement is unsupported."""
import ctypes as C
import json
from benchmarks.weighted_frontier.native import Frontier


class Parent(Frontier):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs); self.borrowers = 0

    def add_seed(self, *args, **kwargs):
        if self.borrowers: raise RuntimeError('cannot change root prior during sampler ownership')
        return super().add_seed(*args, **kwargs)

    def close(self):
        if self.borrowers: raise RuntimeError('close samplers before their parent')
        super().close()


class Persistent:
    def __init__(self, parent, seed):
        self.owner=parent;self.lib=lib=parent.lib
        lib.ps_create.argtypes=[C.c_void_p,C.c_ulonglong];lib.ps_create.restype=C.c_void_p
        lib.ps_free.argtypes=[C.c_void_p]
        lib.ps_advance.argtypes=[C.c_void_p,C.c_double,C.c_size_t];lib.ps_advance.restype=C.c_longlong
        for name in ('ps_state','ps_partition','ps_take'):
            f=getattr(lib,name);f.argtypes=[C.c_void_p];f.restype=C.c_char_p
        self.ptr=lib.ps_create(parent.ptr,seed)
        if not self.ptr:raise RuntimeError(lib.wb_error().decode())
        parent.borrowers+=1

    def advance(self, seconds, work=None):
        if work is None:work=C.c_size_t(-1).value
        return self.owner.checked(self.lib.ps_advance(self.ptr,seconds,work))

    def read(self,name):
        value=getattr(self.lib,name)(self.ptr)
        if value is None:raise RuntimeError(self.lib.wb_error().decode())
        return json.loads(value) if value else None

    def state(self):return self.read('ps_state')
    def partition(self):return self.read('ps_partition')
    def take(self):return self.read('ps_take')
    def close(self):
        if self.ptr:self.lib.ps_free(self.ptr);self.ptr=None;self.owner.borrowers-=1
    def __enter__(self):return self
    def __exit__(self,*_):self.close()
