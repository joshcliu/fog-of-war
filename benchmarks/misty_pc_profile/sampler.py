"""Low-overhead CPU-PC sampler around an unchanged frozen binary.

No native-method wrappers or replacement allocator. Resolution and output happen
after sampling ends. Raw addresses, module bases and times permit independent
offline symbolization; a PC sample is statistical evidence, not a call trace.
"""
import ctypes
import json
from pathlib import Path
import sys
import sysconfig
import time


class DlInfo(ctypes.Structure):
    _fields_ = [('name', ctypes.c_char_p), ('base', ctypes.c_void_p),
                ('symbol', ctypes.c_char_p), ('address', ctypes.c_void_p)]


class Sampler:
    def __init__(self, library):
        self.lib = ctypes.CDLL(str(Path(library).resolve()))
        for name in ('profile_pc', 'profile_ns', 'profile_busy_fixture'):
            getattr(self.lib, name).restype = ctypes.c_uint64
        self.lib.profile_busy_fixture.argtypes = [ctypes.c_uint64]
        self.lib.profile_pc.argtypes = self.lib.profile_ns.argtypes = [ctypes.c_int]
        self.libc = ctypes.CDLL(None)
        self.libc.dladdr.argtypes = [ctypes.c_void_p, ctypes.POINTER(DlInfo)]
        result = self.lib.profile_install()
        if result: raise RuntimeError(f'CPU profiler unavailable/conflicting signal: {result}')
        self.active = False
        self.modules = {}

    def begin(self):
        assert not self.active
        if self.lib.profile_begin(): raise RuntimeError('Cannot start CPU sampling')
        self.active = True

    def end(self):
        if self.active:
            if self.lib.profile_end(): raise RuntimeError('Cannot stop CPU sampling')
            self.active = False

    def snapshot(self):
        assert not self.active
        points = [[self.lib.profile_pc(i), self.lib.profile_ns(i)]
                  for i in range(self.lib.profile_count())]
        for pc, _ in points:
            if pc in self.modules: continue
            info = DlInfo()
            ok = self.libc.dladdr(pc, ctypes.byref(info))
            self.modules[pc] = dict(module=info.name.decode() if ok and info.name else None,
                base=info.base if ok else None, symbol=info.symbol.decode() if ok and info.symbol else None)
        return dict(samples=points, dropped=self.lib.profile_dropped(),
                    addresses={str(pc): self.modules[pc] for pc, _ in points})

    def close(self):
        self.end()
        if self.lib.profile_close(): raise RuntimeError('Cannot restore CPU sampling signal')


def metadata():
    jit = getattr(sys, '_jit', None)
    return dict(python=sys.version, executable=sys.executable,
        jitAvailable=jit.is_available() if jit and hasattr(jit, 'is_available') else None,
        jitEnabled=jit.is_enabled() if jit and hasattr(jit, 'is_enabled') else None,
        gilEnabled=sys._is_gil_enabled() if hasattr(sys, '_is_gil_enabled') else None,
        config={k:sysconfig.get_config_var(k) for k in ('Py_GIL_DISABLED','PY_HAVE_JIT','CONFIG_ARGS')})


def fixtures(library, output):
    import signal
    before = signal.getitimer(signal.ITIMER_PROF)
    sampler = Sampler(library)
    try:
        sampler.begin()
        sampler.lib.profile_busy_fixture(100_000_000)
        sampler.end(); busy = sampler.snapshot()
        assert len(busy['samples']) >= 10 and busy['dropped'] == 0
        assert sum(busy['addresses'][str(pc)]['symbol']=='profile_busy_fixture'
                   for pc, _ in busy['samples']) >= 5, 'sampler did not locate the busy native fixture'
        sampler.begin(); time.sleep(.04); sampler.end(); sleep = sampler.snapshot()
        assert len(sleep['samples']) <= 5, 'CPU sampler counts idle wall time'
    finally:
        sampler.close()
    assert signal.getitimer(signal.ITIMER_PROF) == before
    assert signal.getsignal(signal.SIGPROF) == signal.SIG_DFL
    Path(output).write_text(json.dumps(dict(passed=True, busy=busy, sleep=sleep, runtime=metadata()),indent=2)+'\n')
