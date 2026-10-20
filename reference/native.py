"""Full-position enumeration in C++; Python boards are materialized on demand."""
import ctypes as c
from pathlib import Path
import time

from referee import FowBoard
from reference.belief import BeliefLimit, key

LIBRARY = Path(__file__).resolve().parent / 'assets/libfogbelief.so'


class Positions:
    """Read-only lazy view, avoiding a million Python chess.Board allocations."""
    def __init__(self, owner):
        self.owner = owner

    def __len__(self):
        return self.owner.lib.fb_count(self.owner.handle)

    def values(self):
        return (self.owner.board_at(i) for i in range(len(self)))

    def items(self):
        return ((key(board), board) for board in self.values())

    def __iter__(self):
        return (key(board) for board in self.values())


class NativeBelief:
    def __init__(self, side, capacity=1_000_000, library=LIBRARY):
        self.side, self.capacity = side, capacity
        if not Path(library).exists():
            raise RuntimeError('Run scripts/build_native.py to build the full-position backend')
        self.lib = c.CDLL(str(library))
        signatures = {
            'fb_new': ([c.c_int, c.c_size_t], c.c_void_p),
            'fb_clone': ([c.c_void_p, c.POINTER(c.c_size_t), c.c_size_t], c.c_void_p),
            'fb_delete': ([c.c_void_p], None),
            'fb_error': ([c.c_void_p], c.c_char_p),
            'fb_count': ([c.c_void_p], c.c_size_t),
            'fb_generated': ([c.c_void_p], c.c_uint64),
            'fb_get': ([c.c_void_p, c.c_size_t, c.c_char_p, c.c_size_t], c.c_int),
            'fb_reset': ([c.c_void_p, c.c_char_p], c.c_int),
            'fb_observe': ([c.c_void_p, c.c_char_p, c.c_double], c.c_int),
            'fb_move': ([c.c_void_p, c.c_char_p], c.c_int),
            'fb_inspect': ([c.c_void_p, c.c_char_p, c.c_char_p, c.c_size_t], c.c_int),
            'fb_expand': ([c.c_void_p, c.c_char_p, c.c_char_p, c.c_size_t], c.c_int),
            'fb_retain': ([c.c_void_p, c.POINTER(c.c_size_t), c.c_size_t], c.c_int),
        }
        for name, (args, result) in signatures.items():
            function = getattr(self.lib, name)
            function.argtypes, function.restype = args, result
        self.handle = self.lib.fb_new(side, capacity)
        if not self.handle:
            raise MemoryError('Cannot allocate native belief')
        self.positions = Positions(self)
        self.peak, self.seconds = 1, 0.

    def checked(self, result):
        if result:
            message = self.lib.fb_error(self.handle).decode()
            if message == 'capacity':
                raise BeliefLimit(f'Exact position set exceeds {self.capacity}; no approximation was substituted')
            if message == 'deadline':
                raise TimeoutError('Full enumeration exceeded its time allowance; previous set retained')
            raise RuntimeError(f'Native belief: {message}')

    def board_at(self, index):
        out = c.create_string_buffer(256)
        self.checked(self.lib.fb_get(self.handle, index, out, len(out)))
        return FowBoard(out.value.decode())

    def observe(self, view, seconds=None):
        if seconds is not None and seconds <= 0:
            raise TimeoutError('No enumeration time remaining')
        started = time.perf_counter()
        try:
            self.checked(self.lib.fb_observe(self.handle, view.encode(), seconds or 0.))
            self.peak = max(self.peak, len(self.positions))
        finally:
            self.seconds += time.perf_counter() - started

    def record_move(self, move):
        self.checked(self.lib.fb_move(self.handle, move.uci().encode()))

    def sample(self, count, rng):
        return [self.board_at(i) for i in rng.sample(range(len(self.positions)), min(count, len(self.positions)))]

    def sample_unseen(self, count, rng, represented):
        # Lazy Fisher-Yates permutation: unbiased without replacement, O(k)
        # auxiliary storage in the usual case, no scan/materialization of N.
        n, swaps, result = len(self.positions), {}, []
        for i in range(n):
            if len(result) == count:
                break
            j = rng.randrange(i, n)
            index = swaps.get(j, j)
            swaps[j] = swaps.get(i, i)
            swaps.pop(i, None)
            board = self.board_at(index)
            if key(board) not in represented:
                result.append(board)
        return result

    def inspect(self, board):
        out = c.create_string_buffer(131072)
        self.checked(self.lib.fb_inspect(self.handle, board.fen(en_passant='fen', promoted=True).encode(),
                                        out, len(out)))
        white, black, *moves = out.value.decode().splitlines()
        return (white, black), dict(line.split('\t') for line in moves)

    def reset(self, board):
        self.checked(self.lib.fb_reset(self.handle, board.fen(en_passant='fen', promoted=True).encode()))

    def expand_views(self, board):
        out = c.create_string_buffer(131072)
        self.checked(self.lib.fb_expand(self.handle, board.fen(en_passant='fen', promoted=True).encode(),
                                       out, len(out)))
        return {parts[0]: (parts[2], parts[1])
                for parts in (line.split('\t') for line in out.value.decode().splitlines())}

    def retain_sample(self, count, rng):
        """Research extension only: explicitly turn the full set into particles."""
        indices = rng.sample(range(len(self.positions)), min(count, len(self.positions)))
        array = (c.c_size_t * len(indices))(*indices)
        self.checked(self.lib.fb_retain(self.handle, array, len(indices)))

    def clone(self, count=None, rng=None):
        """Independent checkpoint, including the pending-own-move phase."""
        array = None
        if count is not None:
            indices = rng.sample(range(len(self.positions)), min(count, len(self.positions)))
            array = (c.c_size_t * len(indices))(*indices)
        handle = self.lib.fb_clone(self.handle, array, len(array) if array is not None else 0)
        if not handle:
            self.checked(-1)
        result = object.__new__(NativeBelief)
        result.side, result.capacity, result.lib = self.side, self.capacity, self.lib
        result.handle, result.peak, result.seconds = handle, self.peak, 0.
        result.positions = Positions(result)
        return result

    def adopt(self, other):
        """Commit a fully replayed alternative without changing this adapter."""
        if (self.side, self.capacity) != (other.side, other.capacity):
            raise ValueError('Incompatible belief checkpoint')
        self.handle, other.handle = other.handle, self.handle
        self.peak = max(self.peak, other.peak)
        other.close()

    def close(self):
        if getattr(self, 'handle', None):
            self.lib.fb_delete(self.handle)
            self.handle = None

    def __del__(self):
        self.close()
