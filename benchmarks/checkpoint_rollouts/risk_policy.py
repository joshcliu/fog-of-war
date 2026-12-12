"""Apply the live private king-risk ordering after the final native choice."""
import math
import time


def pick(row):
    guard = row.get("kingGuard") or {}
    if not guard.get("completed") or (guard["endpoint"], guard["digest"]) != (row["endpoint"], row["digest"]):
        return None
    seen, risk = guard["counts"].get(row["move"], (0, 0))
    if not seen or seen != guard["worlds"] or not risk:
        return None
    eligible = [m for m,(n,losses) in guard["counts"].items() if n==seen and losses<risk]
    return min(eligible, key=lambda m:(guard["counts"][m][1], -guard["values"].get(m,-math.inf), m), default=None)


def install():
    from benchmarks.misty_catastrophe_shortcircuit import policy
    parent = policy.Controller
    class RiskRankController(parent):
        def play(self, observations, clock, increment, fixed_iterations=None):
            start=time.monotonic()
            move,row=super().play(observations,clock,increment,fixed_iterations)
            if move is None:
                return move,row
            alt=pick(row)
            if alt is None:
                return move,row
            snap=self.enum.snapshot
            receipt=row["riskRank"]=dict(original=move.uci(), alternative=alt, applied=False)
            legal={m.uci():m for m in self.history.legal_moves()}
            if (alt in legal and snap is not None and self.own==move and self.decision==(snap,move.uci())
                    and (snap.endpoint,snap.digest)==(row["endpoint"],row["digest"])
                    and time.monotonic()<start+min(clock,row["budgetSeconds"])-.008):
                guard=row["kingGuard"]
                assert guard["output"]==move.uci()
                guard["parentOutput"]=move.uci()
                guard.update(output=alt,changed=guard["input"]!=alt,reason="minimum sampled immediate king loss")
                move=self.own=legal[alt]
                self.decision=(snap,alt)
                row["move"]=alt
                receipt["applied"]=True
            row["decisionSeconds"]=time.monotonic()-start
            return move,row
    policy.Controller=RiskRankController

