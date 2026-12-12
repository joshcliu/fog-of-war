"""Mac diagnostic launcher: only replace unavailable parent /proc telemetry.

Never used by Linux studies. No policy, clock, search or guard hook is changed.
Actual child-process RSS is measured by the enclosing diagnostic watchdog.
"""
import argparse
from pathlib import Path
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))


def main():
    p=argparse.ArgumentParser(add_help=False);p.add_argument('--entrypoint',choices=('parent','shield','captor'),required=True)
    a,rest=p.parse_known_args();assert sys.platform=='darwin'
    if a.entrypoint=='parent':from benchmarks.misty_idle_budget import adapter
    elif a.entrypoint=='shield':from benchmarks.misty_king_shield import adapter
    else:from benchmarks.misty_hidden_captor import adapter
    original=Path.read_text
    def read_text(path,*args,**kwargs):
        return '0' if str(path)=='/proc/self/statm' else original(path,*args,**kwargs)
    sys.argv=[adapter.__file__,*rest]
    with patch.object(Path,'read_text',read_text):adapter.main()


if __name__=='__main__':main()
