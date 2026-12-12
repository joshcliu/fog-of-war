"""Run the frozen overnight study on Sketch5's Python 3.10 match installation."""
from pathlib import Path
import runpy
import sys
from unittest.mock import patch

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parents[1]))
from benchmarks.v7_fresh_grid.study import engine, field

if __name__=='__main__':
    # The archived adapter installer uses hashlib.file_digest, added in Python 3.11.
    # Pin the same bytes with the repository's portable SHA-256 implementation.
    with patch.object(field,'sha',engine.digest):
        runpy.run_path(str(HERE/'study.py'),run_name='__main__')
