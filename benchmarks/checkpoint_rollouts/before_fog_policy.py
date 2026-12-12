"""Use exact privately executable opening-defense values before the queen disappears."""
import json
import math
import time


def pick(row,view,legal,table):
    s=row.get("snapshot") or {}
    g=row.get("kingGuard") or {}
    if (row["ply"]!=4 or row.get("source")!="search" or row.get("error") or not g.get("completed")
            or row["roots"]!=[table["fen"]] or view!=table["view"] or legal!=set(table["bounds"])
            or s.get("coverage")!="exact" or row["currentWorlds"]!=1 or s.get("size")!=1 or g["worlds"]!=1
            or row["truncated"] or row["droppedContinuations"]
            or (s["endpoint"],s["digest"])!=(row["endpoint"],row["digest"])
            or (g["endpoint"],g["digest"])!=(row["endpoint"],row["digest"])):
        return None
    current=row["move"]
    v=g["values"]
    if g["counts"].get(current)!=[1,0] or not math.isfinite(v.get(current,math.nan)):
        return None
    options=[current]+sorted((m for m in legal if m!=current and g["counts"].get(m)==[1,0]
          and math.isfinite(v.get(m,math.nan)) and v[m]>=v[current]-.08),key=lambda m:(-v[m],m))[:2]
    best=max(options,key=lambda m:table["bounds"][m]["lo"])
    gain=table["bounds"][best]["lo"]-table["bounds"][current]["hi"]
    return dict(original=current,alternative=best,options=options,certifiedGain=gain,recommended=gain>=.2,applied=False)


def install(directory):
    from benchmarks.misty_catastrophe_shortcircuit import policy
    table=json.loads((directory/"before-fog-table.json").read_text())
    parent=policy.Controller
    class Controller(parent):
        def play(self,observations,clock,increment,fixed_iterations=None):
            start=time.monotonic()
            move,row=super().play(observations,clock,increment,fixed_iterations)
            if move is None or row["ply"]!=4 or fixed_iterations is not None:
                return move,row
            snapshot=self.enum.snapshot
            if snapshot is None or self.own!=move or self.decision!=(snapshot,move.uci()):
                return move,row
            legal={m.uci():m for m in self.history.legal_moves()}
            note=pick(row,self.history.current,set(legal),table)
            if note:
                row["beforeFog"]=note
                if note["recommended"] and time.monotonic()<start+min(clock,row["budgetSeconds"])-.008:
                    selected=note["alternative"]
                    guard=row["kingGuard"]
                    assert guard["output"]==move.uci()
                    guard.update(parentOutput=move.uci(),output=selected,changed=selected!=guard["input"],
                                 reason="private opening continuation safety bound")
                    move=self.own=legal[selected]
                    self.decision=(snapshot,selected)
                    row["move"]=selected
                    note["applied"]=True
                row["decisionSeconds"]=time.monotonic()-start
            return move,row
    policy.Controller=Controller
