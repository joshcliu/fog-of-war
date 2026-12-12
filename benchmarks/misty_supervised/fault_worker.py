"""Diagnostic-only real-worker stall after its first current search publication."""
import ctypes
from pathlib import Path
import runpy
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.misty_supervised import publication

def main():
    # The preflight explicitly provides the compiled development fixture path.
    import os
    lib=ctypes.CDLL(os.environ['SUPERVISOR_FIXTURE_LIBRARY'])
    lib.profile_busy_fixture.argtypes=[ctypes.c_uint64];lib.profile_busy_fixture.restype=ctypes.c_uint64
    original=publication.install
    def install(runtime,publish):
        injected=False
        def wrap(value):
            nonlocal injected
            publish(value)
            if value['stage']=='search_policy' and not injected:
                injected=True
                # CPU time rather than wall time: suspension cannot finish the
                # injected work. It must resume on a later charged own turn.
                lib.profile_busy_fixture(1200000000)
        return original(runtime,wrap)
    publication.install=install
    runpy.run_module('benchmarks.misty_supervised.worker',run_name='__main__')

if __name__=='__main__':main()
