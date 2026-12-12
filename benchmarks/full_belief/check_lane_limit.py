"""Regression for protocol worker ceilings on hosts with more available lanes."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
from benchmarks.misty_issue_combination.parallel_remainder import allocate

def check():
    topology={str(cpu):dict(node="node0",siblings=[cpu//2*2,cpu//2*2+1]) for cpu in range(256)}
    resource=dict(reserveGiB=32,rssGateGiB=4)
    for jobs,cap,memory_gib,expected in ((48,32,1024,32),(4,32,1024,4),(48,32,48,4),(48,None,1024,48)):
        config=dict(resource)
        if cap is not None:
            config["maximumWorkers"]=cap
        lanes=allocate(topology,memory_gib*2**30,jobs,config)
        assert len(lanes)==expected and len({c for lane in lanes for c in lane})==4*expected
    print("Four scheduler cases passed")

if __name__=="__main__":
    check()
