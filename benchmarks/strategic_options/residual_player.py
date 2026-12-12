"""A frozen native move followed by an optional, interruptible private search on its spare clock."""
from time import monotonic
from capture_residual import capture
from residual_core import Reuse


class Player:
    def __init__(self,root):
        self.model=Reuse(root/"wide-policy.so",root/"opponent-replies.npz")
        self.views=[]
        self.window=-1

    def play(self,ledger,row,legal,final):
        native=row["move"]
        original=dict(move=native,source="native",stages=[])
        if not 16 <= row["ply"] <= 95 or self.window==(row["ply"]-16)//10:
            return original
        if len(self.views)!=row["ply"]+1:
            raise ValueError("Missing private observation history")
        info=capture(ledger,row,final)
        if info is None or info["reason"]!="sampled" or final-monotonic()<=.05:
            return original
        self.window=(row["ply"]-16)//10
        snapshot=ledger.snapshot
        actions=[native,info["alternative"]]
        start=monotonic()
        result=self.model.choose(row,self.views,actions,row["roots"]+info["extra"],final-.05)
        elapsed=monotonic()-start
        ledger.validate(snapshot)
        on_time=[s for s in result["stages"] if start+s["seconds"]<=final-.05]
        if not on_time or monotonic()>=final:
            return dict(original,seconds=elapsed,sampled=128,deliveryLate=monotonic()>=final)
        last=on_time[-1]
        move=actions[last["choice"]]
        if move not in legal:
            raise ValueError("Private policy proposed an illegal move")
        return dict(move=move,source=f"checked {last['n']}",stages=on_time,actions=actions,seconds=elapsed,
                    headroomAtStart=final-start,extraWorlds=len(info["extra"]))
