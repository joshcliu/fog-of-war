"""Diagnostic-only native SEE binding. No playing launcher imports this module."""
import ctypes
import time


class Exchange:
    def __init__(self, library, runtime):
        self.runtime = runtime
        self.library = ctypes.CDLL(str(library))
        self.function = self.library.fow_max_material_gain
        self.function.argtypes = [ctypes.POINTER(ctypes.c_uint64), ctypes.c_int,
            ctypes.c_int, ctypes.c_double, ctypes.c_double]
        self.function.restype = ctypes.c_int
        self.calls = 0

    def __call__(self, board, my_color, min_cp):
        self.runtime.guard_check()
        current = self.runtime.CURRENT
        seconds = .05
        if current is not None and current.guard_active:
            seconds = min(seconds, max(0., current.deadline - .01 - time.monotonic()))
        bits = (ctypes.c_uint64 * 8)(board.occupied_co[True], board.occupied_co[False],
            board.pawns, board.knights, board.bishops, board.rooks, board.queens, board.kings)
        self.calls += 1
        result = self.function(bits, bool(board.turn), bool(my_color), float(min_cp), seconds)
        if result == -2:
            raise self.runtime.BudgetExpired('native static-exchange deadline')
        if result < 0:
            raise ValueError('native static-exchange rejected input: '+str(result))
        self.runtime.guard_check()
        return result
