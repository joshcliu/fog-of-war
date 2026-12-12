"""Batched native computation of the Python reference's per-world sort keys."""
import ctypes as ct
from pathlib import Path

_lib = ct.CDLL(str(Path(__file__).with_name("king_masks.so")))
_kernel = _lib.king_masks
_kernel.argtypes = [ct.POINTER(ct.c_char_p),ct.c_size_t,ct.c_int,
                    ct.POINTER(ct.c_uint64),ct.POINTER(ct.c_uint8),ct.POINTER(ct.c_uint8)]
_kernel.restype = ct.c_int


def batch(fens, side):
    n = len(fens)
    data = (ct.c_char_p*n)(*(f.encode("ascii") for f in fens))
    masks = (ct.c_uint64*n)()
    own = (ct.c_uint8*n)()
    enemies = (ct.c_uint8*n)()
    if not _kernel(data,n,int(side),masks,own,enemies):
        raise ValueError("invalid placement in current belief")
    return [(mask if k<64 else -1, enemy) for mask,k,enemy in zip(masks,own,enemies)]
