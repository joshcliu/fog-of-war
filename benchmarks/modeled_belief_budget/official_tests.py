"""Run existing independent oracle tests against the copied frozen library."""
from pathlib import Path
import sys
import unittest
root=Path(__file__).resolve().parents[2]
snapshot=Path(sys.argv[1]).resolve()
sys.path[:0]=[str(snapshot),str(root/'vendor/mit-starter'),str(root/'agent'),str(root/'tests')]
import reference.native
if reference.native.LIBRARY != snapshot/'reference/assets/libfogbelief.so':
    raise RuntimeError('Wrong native library in oracle tests')
suite=unittest.defaultTestLoader.discover(str(root/'tests'),pattern='test_native.py')
result=unittest.TextTestRunner(verbosity=2).run(suite)
if not result.wasSuccessful() or result.skipped or result.testsRun==0:raise SystemExit(1)
