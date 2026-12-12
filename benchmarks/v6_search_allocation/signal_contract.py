"""Verify the repeated-stream gate on planted, null, noisy and invalid outcomes."""
import gzip
import json
from pathlib import Path
import random
import tempfile

from benchmarks.v6_search_allocation.repeat_signal import ARMS, analyze, referee, tag


def run(spec):
    from benchmarks.v6_live_forks.study import points
    specs=[s for s in spec["families"] if s["stage"]=="terminal"]
    assert len(specs)==48 and len(set(s["seed"] for s in specs))==48
    used=set()
    for s in specs:
        streams={r[2] for r in s["arms"]}
        assert len(streams)==4 and not used.intersection(streams)
        used.update(streams)
        assert len(s["arms"])==len({r[1] for r in s["arms"]})==16
        for i in range(4):
            group=[r for r in s["arms"] if r[1] in [tag(i,a) for a in (*ARMS,"repeat")]]
            assert sorted(r[0] for r in group)==["challenger","leader","native","native"]
            assert len({r[2] for r in group})==1

    with tempfile.TemporaryDirectory() as tmp:
        out=Path(tmp)
        for i,s in enumerate(specs):
            d=out/s["id"];d.mkdir()
            rng=random.Random(s["seed"]);b=referee.FowBoard();initial=[]
            for _ in range(8+s["side"]):
                move=rng.choice(referee.fow_moves(b));initial.append(dict(move=move.uci()));b.push(move)
            with gzip.open(d/"origin.json.gz","wt") as f:json.dump(dict(trace=initial),f)
            arms=[]
            for role,t,stream in s["arms"]:
                p=int(role==("leader","challenger")[i%2])
                winner=("1-0","0-1")[s["side"] if p else 1-s["side"]]
                outcome=dict(result=winner,failedSide=None)
                assert points(outcome,s["side"])==p
                arms.append(dict(tag=t,choice=referee.fow_moves(b)[0].uci(),outcome=outcome,
                                 activated=int(role!="native"),futureStreamsSynchronized=True))
            (d/"result.json").write_text(json.dumps(dict(status="complete",arms=arms)))
        sample=analyze(out,spec)
        assert sample["passed"] and sample["gainsVsFixed"]["native"]==1.
        for s in specs:
            f=out/s["id"]/"result.json";r=json.loads(f.read_text())
            for a in r["arms"]:a["outcome"]["result"]="1/2-1/2"
            f.write_text(json.dumps(r))
        null=analyze(out,spec)
        assert not null["passed"] and list(null["gainsVsFixed"].values())==[0.,0.,0.]
        # Perfectly reversed halves must not create a fake oracle gain.
        from benchmarks.v6_search_allocation.repeat_signal import crossfit
        assert crossfit([[.5,1,0],[.5,1,0],[.5,0,1],[.5,0,1]])[0][0]==-.5
        f=out/specs[0]["id"]/"result.json";r=json.loads(f.read_text());r["arms"][0]["choice"]=None
        f.write_text(json.dumps(r));assert not analyze(out,spec)["integrity"]
    return dict(passed=True,origins=len(specs),maxTerminalBranches=16*len(specs),
                plantedHeterogeneityDetected=True,nullRejected=True,reversedHalvesLose=True,invalidFocalChoiceCaught=True)


if __name__=="__main__":
    import sys
    print(json.dumps(run(json.loads(Path(sys.argv[1]).read_text()))))
