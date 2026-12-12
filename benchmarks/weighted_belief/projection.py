"""Aggregate readout over current boards, retaining mass from all rule histories."""
import ctypes as C
from benchmarks.weighted_belief.native import Native


class Projected(Native):
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.lib.wb_projection.argtypes=[C.c_void_p]
        self.lib.wb_projection.restype=C.c_char_p

    def projection(self):
        return {fen:float(mass) for line in self.lib.wb_projection(self.ptr).decode().splitlines()
                for fen,mass in [line.split('\t')]}
