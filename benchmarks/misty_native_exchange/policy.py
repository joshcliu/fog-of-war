"""Opt-in Idle Budget controller using the verified instance-local exchange port."""
import hashlib
from pathlib import Path

from benchmarks.misty_idle_budget.policy import Controller as Parent


class Controller(Parent):
    def __init__(self, side, seed, stage=None, native_exchange=False, exchange_library=None):
        if native_exchange and not exchange_library:
            raise ValueError('Native exchange requires its frozen library')
        self.native_exchange = bool(native_exchange)
        self.exchange = None
        self.native_timeouts = self.native_errors = 0
        self.library_hash = None
        super().__init__(side, seed, stage)
        if native_exchange:
            try:
                from fow_chess import engine_v2
                from benchmarks.misty_native_exchange.patch import install
                library = Path(exchange_library).resolve()
                self.library_hash = hashlib.sha256(library.read_bytes()).hexdigest()
                self.exchange = install(self.strategy._engine, engine_v2, library, enabled=True)
                call = self.exchange.function

                def observed(*args):
                    result = call(*args)
                    self.native_timeouts += int(result == -2)
                    self.native_errors += int(result < 0 and result != -2)
                    return result

                self.exchange.function = observed
            except BaseException:
                self.close()
                raise

    def play(self, observations, clock, increment, fixed_iterations=None):
        calls = self.exchange.calls if self.exchange else 0
        timeouts = self.native_timeouts
        move, row = super().play(observations, clock, increment, fixed_iterations)
        if self.native_exchange:
            if self.native_errors:
                raise ValueError('Native exchange reported an invalid input or internal error')
            row['nativeExchange'] = dict(enabled=True, calls=self.exchange.calls-calls,
                timeouts=self.native_timeouts-timeouts, errors=self.native_errors,
                librarySha256=self.library_hash)
        return move, row
