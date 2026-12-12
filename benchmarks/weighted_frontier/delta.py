"""Lossless diagnostic deltas; no playing bot imports this wrapper."""
import ctypes as C
from benchmarks.weighted_frontier.native import Frontier


class Delta(Frontier):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.lib.wb_delta_forget.argtypes=[C.c_void_p]
        self.lib.wb_delta.argtypes=[C.c_void_p];self.lib.wb_delta.restype=C.c_char_p

    def changes(self):
        raw=self.lib.wb_delta(self.ptr)
        if raw is None:raise RuntimeError(self.lib.wb_error().decode())
        lines=raw.decode().splitlines();assert lines[0] in ('0','1')
        rows=[]
        for line in lines[1:]:
            fen,mass,reps=line.split('\t');rows.append([fen,reps,float(mass)])
        return dict(replaceRows=lines[0]=='1',deltaRows=rows)

    def close(self):
        if self.ptr:self.lib.wb_delta_forget(self.ptr)
        super().close()
