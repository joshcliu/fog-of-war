"""Qualify history-exact pursuit plans on real private observation streams."""
from collections import Counter
from pathlib import Path
from time import monotonic
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.early_trap.attack_survey import AttackOracle
from benchmarks.submission_composition.study import read,save,sha
from referee import FowBoard, fow_moves, observation, outcome, position_key
from research.contingent_king_search import verify
from research.reset_king_proof import find_win,private_context,reconstruct

PLAN=Path(__file__).with_name("reset_proof.json")


def candidates(spec, eligible_plies, dev):
    frames=read(ROOT/spec["path"])["frames"]
    board=FowBoard()
    for i,f in enumerate(frames[:-1]):
        if i in eligible_plies and (not dev or i==dev["ply"]):
            side="white" if board.turn else "black"
            if any(s in f[side] for s in ("RQ" if board.turn else "rq")):
                views=[h[side] for h in frames[:i+1]]
                actions={t:frames[t+1]["move"] for t in range(int(not board.turn),i,2)}
                anchor,rights=private_context(board.turn,views,actions)
                if anchor is not None and rights==0 and i-anchor<=16:
                    return i,board.turn,anchor,views,actions,[m.uci() for m in fow_moves(board)]
        board.push_uci(frames[i+1]["move"])
    return None


def solve(spec,inputs,lib):
    i,white,anchor,views,actions,menu=inputs
    start=monotonic()
    history,why,peak=reconstruct(white,views,actions,anchor,start+1.5)
    row=dict(id=spec["id"],split=spec["split"],opening=spec["opening"],ply=i,white=white,anchor=anchor,
             peakHistories=peak,historyStatus=why,reconstructed=monotonic()-start)
    if history is None:
        return row
    # Every admissible hidden path must also agree with the actual private menu.
    assert all(b.turn==white and {m.uci() for m in fow_moves(b)}==set(menu) for b,_ in history)
    row["histories"]=len(history);row["placements"]=len({position_key(b) for b,_ in history})
    row["policy"],row["status"]=find_win(history,menu,lib,start+1.5)
    row["seconds"]=monotonic()-start
    # Verify private proof against every reconstructed history outside the live allowance.
    if row["policy"]:
        a=row["policy"];responses={(v,w):m for v,w,m in a["replies"]}
        assert all(verify(b,a["move"],responses,ledger)=="win" for b,ledger in history)
    # Descriptive control replayed only after the proposed private decision is final.
    frames=read(ROOT/spec["path"])["frames"];actual=frames[i+1]["move"]
    row["recorded"]=actual
    row["recordedProof"],row["recordedStatus"]=find_win(history,[actual],lib,monotonic()+1.5)
    return row


def factual(spec,row):
    frames=read(ROOT/spec["path"])["frames"];board=FowBoard();counts=Counter({position_key(board):1})
    for f in frames[1:row["ply"]+1]:
        board.push_uci(f["move"]);counts[position_key(board)]+=1
    assert observation(board,board.turn)==frames[row["ply"]]["white" if board.turn else "black"]
    post=board.copy();post.push_uci(frames[row["ply"]+1]["move"]);n=counts.copy();n[position_key(post)]+=1
    label=outcome(post,n)
    result=dict(actualAfterRecorded=label)
    if row.get("policy"):
        a=row["policy"];replies={(v,w):m for v,w,m in a["replies"]}
        result["actualCertificate"]=verify(board,a["move"],replies,counts)
        assert result["actualCertificate"]=="win"
    return result


def main():
    p=read(PLAN);out=ROOT/"results"/p["id"];out.mkdir(exist_ok=False);save(out/"protocol.json",p)
    try:
        cycle=ROOT/p["cycleStudy"];specs=read(cycle/"roster.json");by_id={s["id"]:s for s in specs}
        # Only the private structural prefilter is used. The outcome field is never read.
        eligible={g["id"]:{r[0] for r in g["actions"]} for g in read(cycle/"labels.json")}
        files=[PLAN,Path(__file__),ROOT/"research/reset_king_proof.py",ROOT/"research/contingent_king_search.py",
               cycle/"roster.json",cycle/"labels.json",ROOT/p["oracle"],ROOT/"vendor/mit-starter/referee.py"]
        save(out/"pins.json",{str(x.relative_to(ROOT)):sha(x) for x in files})
        dev=p["development"];seed=by_id[dev["id"]]["seed"];lib=AttackOracle(ROOT/p["oracle"])
        transfer=[s for s in specs if s["split"] in ("test","linux") and s.get("seed")!=seed]
        rows=[]
        for s in [by_id[dev["id"]],*transfer]:
            assert sha(ROOT/s["path"])==s["sha256"]
            inp=candidates(s,eligible[s["id"]],dev if s["id"]==dev["id"] else None)
            if inp:
                rows.append(solve(s,inp,lib))
        assert rows and rows[0]["id"]==dev["id"]
        save(out/"sealed.json",rows)
        checks=[factual(by_id[r["id"]],r) for r in read(out/"sealed.json")]
        save(out/"audit.json",checks)
        new=[r for r in rows[1:] if r.get("policy") and not r.get("recordedProof")]
        n=len({r["opening"] for r in new})
        result=dict(transferSurvey=len(transfer),eligible=len(rows)-1,proofs=sum(bool(r.get("policy")) for r in rows[1:]),
                    outcomes=dict(Counter(r.get("status",r["historyStatus"]) for r in rows[1:])),
                    development=rows[0],developmentAudit=checks[0],distinctImprovements=n,passed=n>=6,
                    sealed=sha(out/"sealed.json"),audit=sha(out/"audit.json"))
        save(out/"review.json",result);print(result)
    except BaseException as exc:
        save(out/"failure.json",dict(error=repr(exc)));raise


if __name__=="__main__":
    with compute_slot("private draw history and hidden king proof study"):
        main()
