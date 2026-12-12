"""Fixed-work parity subprocess, usable with either pinned or candidate Python."""
import argparse,json,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.misty_scheduled.adapter import configure

def main():
    p=argparse.ArgumentParser();p.add_argument('--stockfish');p.add_argument('--case');p.add_argument('--seed',type=int)
    p.add_argument('--bounded',action='store_true');a=p.parse_args();configure(a.stockfish)
    import chess
    from benchmarks.misty_variants.recovery_worker import Worker
    w=Worker('main',True,a.seed)
    if a.bounded:
        from benchmarks.misty_scheduled.adapter import LedgerEnumerator
        e=LedgerEnumerator(True,a.seed);w.enum=w.strategy._engine.enumerator=e
    events=json.loads(Path(a.case).read_text())['events'][:9]
    w.advance(events)
    try:
        if a.bounded:
            import time,fow_bounded as runtime
            w.enum.advance(time.monotonic()+10)
            assert w.enum.native.finished() and not w.enum.native.stats()[4]
            with runtime.Turn(time.monotonic()+60,time.monotonic()+59,8,w.enum.digest):
                result=w.search(None,128)
        else:result=w.search(None,128)
        print(json.dumps(result,sort_keys=True),flush=True)
    finally:w.strategy.close()
if __name__=='__main__':main()
