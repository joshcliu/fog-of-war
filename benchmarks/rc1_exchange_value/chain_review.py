"""Audit whether a piece that entered a hidden line quietly blundered or first won material."""
import json,sys
from collections import Counter,defaultdict
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.rc1_exchange_value.first_lead import ID,load,balance,index,PRICE
from benchmarks.rc1_exchange_value.trades import safe
from benchmarks.submission_composition.study import read,save,sha
import chess,referee

def analyze(r):
    f=r["first"];i=f["ply"];path=ROOT/r["path"];assert sha(path)==r["digest"]
    frames=load(path)["frames"];side=f["leader"];sign=1 if side=="white" else -1
    before=frames[i-2];land=frames[i-1];finish=frames[i]
    net=(balance(finish["board"])-balance(before["board"]))*sign
    debit=(balance(before["board"])-balance(land["board"]))*sign
    assert net==f["gain"]-debit and debit>=0
    prior=land["move"];b=referee.FowBoard();rep=Counter({referee.position_key(b):1})
    for frame in frames[1:i-1]:
        b.push(b.parse_uci(frame["move"]));rep[referee.position_key(b)]+=1
    assert len(b.move_stack)==i-2 and before["board"][index(prior[:2])].lower() in "nbrqp"
    a=b.parse_uci(prior);kind="capture" if b.is_capture(a) else "quiet"
    if a.promotion:kind="promotion"
    assert f["attacker"].isupper()==(side=="white")
    recaps=[]
    for frame in (land,finish):
        b.push(b.parse_uci(frame["move"]));rep[referee.position_key(b)]+=1
    for move in referee.fow_moves(b):
        if move.to_square==index(f["action"][2:4]) and b.is_capture(move) and safe(b,move,rep)[0]:
            recaps.append(move.uci())
    return dict(game=r["game"],path=r["path"],panel=r["panel"],first=i,leader=side,
                leadBefore=(balance(before["board"])*sign),leadAfter=f["advantage"],nativePoints=r["points"],
                lastMove=prior,kingReply=f["action"],entry=kind,gain=f["gain"],paid=debit,net=net,
                opener=f["victim"],taker=f["attacker"],recaptures=sorted(recaps),
                actualNext=frames[i+1]["move"])

def main():
    base=ROOT/"results"/ID;out=base/"exchange-chains";out.mkdir(exist_ok=False)
    items=read(base/"games.json")
    rows=[analyze(r) for r in items if r["first"] and r["first"].get("walkedIntoHidden")]
    save(out/"rows.json",rows);res={}
    for tag,group in (("public",[r for r in rows if r["panel"]=="top5"]),("linux",[r for r in rows if r["panel"]!="top5"])):
        cells={}
        for kind in ("quiet","capture","promotion"):
            sub=[r for r in group if r["entry"]==kind]
            cells[kind]=dict(n=len(sub),gainAtLeastThree=sum(r["net"]>=3 for r in sub),
                      alreadyAheadThree=sum(r["leadBefore"]>=3 for r in sub),
                      canRecapture=sum(bool(r["recaptures"]) for r in sub),
                      didRecapture=sum(r["actualNext"] in r["recaptures"] for r in sub))
        res[tag]=cells
    save(out/"summary.json",res);print(json.dumps(res))

if __name__=="__main__":main()
