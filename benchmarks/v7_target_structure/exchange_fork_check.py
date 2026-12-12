"""Verify fork harness wire/feedback and scoring locally, without launching chess engines."""
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

from benchmarks.v7_target_structure import exchange_fork_games as forks


def check(case):
    frames=case["prefix"]
    endpoint=len(frames)-1
    seen=[]
    class WireWorker:
        def __init__(self,args,role,side):
            self.side=int(side=="b")
            self.role=role
            self.n=0
            self.latest=None
            self.seed=args.seed
            assert self.seed==case["seeds"][self.side]

        def send(self,packet):
            lines=packet.decode().splitlines()
            seq,actual,forced,bank,_,length=lines[0].split()
            ply=self.n*2+self.side
            assert int(seq)==self.n+1
            if ply<=endpoint:
                expected_actual=frames[ply-1]["move"] if ply-2>=len(case["opening"]) else "-"
                expected_forced=case["opening"][ply] if ply<len(case["opening"]) else "-"
                assert actual==expected_actual and forced==expected_forced
                assert abs(float(bank)-frames[ply]["clocks"][self.side])<.00001
                assert lines[1:]==[f[("white","black")[self.side]] for f in frames[max(0,ply-1):ply+1]]
            assert len(lines)-1==int(length)
            self.latest=dict(seq=int(seq),choice=forced if forced!="-" else "synthetic",
                             positions=case["privateWorlds"])
            seen.append((self.role,self.side,ply,actual))
            self.n+=1

        def read(self,deadline):
            return self.latest

        def close(self):
            pass

        def resume(self):
            pass

    with ExitStack() as scope, patch.object(forks.live.player,"Worker",WireWorker):
        game,seats,receipt=forks.restore(case,4,scope)
        assert game.frames==frames and receipt["proposed"]=="synthetic"
        assert game.clocks[case["side"]]+2==case["postClocks"][case["side"]]
        assert len(seen)==len(frames)*2
        acting=seats[case["side"]]
        next_seq=acting.context[0]+1
        hook=forks.PrivateFollow(case,next_seq)
        views=tuple(case["policy"][0]["sights"])
        new_move=case["policy"][0]["action"]
        # A native snapshot replaces the pending feedback with the actual forced setup.
        # Stand-in workers here exercise the subsequent release supervisor messages.
        controller=forks.controller()(acting.args,*acting.workers,(next_seq-1,case["selected"]))
        assert next(controller) is None
        acting.args.intercept=hook
        try:
            for view in views:
                assert controller.send(view) is None
            row,context=controller.send("180")
            assert row["move"]==new_move and context==(next_seq,new_move)
            for view in views:
                assert controller.send(view) is None
            row,context=controller.send("180")
            assert row["move"]=="synthetic"
            assert [x[-1] for x in seen[-4:]]==[case["selected"]]*2+[new_move]*2
        finally:
            controller.close()
        return dict(index=case["index"],privatePackets=len(frames)*2,followupFeedbackWorkers=2)


def main():
    cases=forks.origins.collect()
    rows=[check(c) for c in cases]
    pairs=[]
    for c in cases:
        for _ in c["streams"]:
            outcome=dict(result="1-0",reason="King capturable",failedSide=None)
            pairs.append(dict(index=c['index'],side=c["side"],family=c["family"],
                              outcomes={a:outcome for a in forks.ARMS}))
    zero=forks.summary(pairs)
    assert zero["pointDifference"]==0 and zero["openingCluster95"]==[0,0] and not zero["advance"]
    file=forks.origins.LOCAL/"harness-check.json"
    forks.write(file,dict(protocol=forks.digest(forks.PLAN),source=forks.digest(Path(__file__)),cases=rows,
                         identicalControlDifference=zero["pointDifference"],engineGames=0))


if __name__=="__main__":
    main()
