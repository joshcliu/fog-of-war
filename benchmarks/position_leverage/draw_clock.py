"""Can a fog player tell when the no-progress draw is close enough to change a decision?"""
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from benchmarks.compute_slot import compute_slot
from benchmarks.durable_defense.register import COHORTS
from benchmarks.submission_composition.study import read,save
from referee import FowBoard, fow_moves


class PrivateClock:
    def __init__(self,white):
        self.white=white
        self.low=self.high=0
        self.enemy_pawns=8

    def observe(self, before, after, own_action):
        enemy="p" if self.white else "P"
        own="PNBRQK" if self.white else "pnbrqk"
        if own_action:
            a,b=chess.parse_square(own_action[:2]),chess.parse_square(own_action[2:4])
            pawn=before[a].lower()=="p"
            captured=before[b] not in "-?"
            assert before[a] in own and before[b]!="?"
            ep=pawn and a%8!=b%8 and not captured
            if ep or before[b]==enemy:
                self.enemy_pawns-=1
            reset=pawn or captured
            quiet=not reset
        else:
            captured=sum(before.count(c)-after.count(c) for c in own)>0
            prev={i for i,c in enumerate(before) if c==enemy}
            curr={i for i,c in enumerate(after) if c==enemy}
            assert len(prev)<=self.enemy_pawns and len(curr)<=self.enemy_pawns
            reset=captured or any(after[i] not in (enemy,"?") for i in prev) or any(before[i] not in (enemy,"?") for i in curr)
            quiet=not reset and len(prev & curr)==self.enemy_pawns
        self.low=self.low+1 if quiet else 0
        self.high=0 if reset else self.high+1


def audit(games):
    totals=Counter()
    sample=[]
    unique=set()
    for identity,replay,side,telemetry in games:
        frames=replay["frames"]
        history=tuple(f["move"] for f in frames[1:])
        if history in unique:
            totals["duplicateTrajectories"]+=1
            continue
        unique.add(history)
        trackers=[PrivateClock(True),PrivateClock(False)]
        board=FowBoard()
        seen=set()
        for ply,(f,g) in enumerate(zip(frames,frames[1:])):
            seat=ply%2
            move=g["move"]
            actual=board.halfmove_clock
            for t in trackers:
                assert t.low<=actual<=t.high, (identity,ply,actual,t.low,t.high)
            t=trackers[seat]
            if side is None or side==("white","black")[seat]:
                totals["decisions"]+=1
                seen.add("games")
                if actual>=80:
                    totals["trueNear"]+=1
                    seen.add("gamesNear")
                    if telemetry is not None:
                        roots=telemetry[ply].get("roots",[])
                        if roots:
                            clocks=[int(s.split()[4]) for s in roots]
                            totals["nearWithRoots"]+=1
                            totals["nearRootsAllReportNear"]+=int(min(clocks)>=80)
                            totals["nearRootsAllZero"]+=int(max(clocks)==0)
                if t.high>=80:
                    totals["possiblyNear"]+=1
                if t.low>=80:
                    totals["certifiedNear"]+=1
                    seen.add("certifiedGames")
                    actions=fow_moves(board)
                    # Referee only measures the existence of a reset alternative after the private certificate.
                    if any(board.is_zeroing(a) for a in actions) and any(not board.is_zeroing(a) for a in actions):
                        totals["certifiedChoice"]+=1
                        if "gameWithChoice" not in seen:
                            sample.append(dict(origin=identity,ply=ply,lower=t.low,upper=t.high,actual=actual,action=move))
                        seen.add("gameWithChoice")
            for i,name in enumerate(("white","black")):
                trackers[i].observe(f[name],g[name],move if i==seat else None)
            board.push_uci(move)
        totals.update(seen)
        if replay.get("reason")=="50-move rule": totals["fiftyMoveDraws"]+=1
    return dict(counts=dict(totals),examples=sample)


def main():
    dest=ROOT/"results/local-draw-clock-2026-11-15-v1"
    dest.mkdir(exist_ok=False)
    corpus=ROOT/"data/public-top20-2026-11-12-v1/manifest.json"
    sources=[ROOT/"results"/c/"protocol.json" for c in COHORTS]
    pins={str(p.relative_to(ROOT)):sha256(p.read_bytes()).hexdigest() for p in [*sources,corpus,Path(__file__)]}
    save(dest/"design.json",dict(inputs=pins,method="Predeclared supply audit. A near-draw turn has at least 80 of the 100 quiet plies. Construct conservative bounds solely from the player's observations and own moves. Deduplicate exact trajectories. Referee labels and available reset versus quiet moves are read after the certificate. Gate a future strategy study only for at least eight independent frozen-bot games offering both actions on a privately certified turn. Public evidence cannot pass the bot's gate."))
    def local():
        for p in map(read,sources):
            for s in p["games"]:
                if s["stage"]=="population":
                    d=ROOT/p["output"]/s["id"]/"game"
                    rows={r["ply"]:r for r in map(json.loads,(d/"candidate.jsonl").read_text().splitlines())}
                    yield p["id"]+"/"+s["id"],read(d/"replay.json"),s["color"],rows
    def public():
        manifest=read(corpus)
        assert manifest["bothTop20"] and manifest["activeVersionsOnly"]
        for item in manifest["games"]:
            data=(ROOT/item["path"]).read_bytes()
            assert sha256(data).hexdigest()==item["sha256"]
            yield item["id"],json.loads(data),None,None
    ours=audit(local())
    save(dest/"frozen.json",ours)
    outside=audit(public())
    save(dest/"public.json",outside)
    print("frozen",ours["counts"],"public",outside["counts"],flush=True)


if __name__=="__main__":
    with compute_slot("private draw clock feasibility and retrospective referee audit"):
        main()
