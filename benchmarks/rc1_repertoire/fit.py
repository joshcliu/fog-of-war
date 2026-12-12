"""Fit a Black four-turn repertoire from strictly private observation/action keys."""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import referee
from uniform_random import ObservationTracker
from benchmarks.paper_clock.study import save, sha
from benchmarks.private_openings.policy import history_key


def decisions(game):
    board = referee.FowBoard()
    tracker = ObservationTracker(False)
    views, moves = [], []
    for i, frame in enumerate(game["frames"][:8]):
        if i:
            board.push_uci(frame["move"])
        assert referee.observation(board,False) == frame["black"]
        views.append(frame["black"])
        tracker.observe(views[-1])
        if i%2 and i+1<len(game["frames"]):
            key=history_key("black",views,moves)
            action=game["frames"][i+1]["move"]
            legal=sorted(m.uci() for m in tracker.legal_moves())
            assert legal==sorted(m.uci() for m in referee.fow_moves(board)) and action in legal and key
            yield key,action,legal
            tracker.record_move(referee.chess.Move.from_uci(action))
            moves.append(action)


def main(protocol):
    plan=json.loads(protocol.read_text())
    root=ROOT/plan["dataset"]
    manifest=json.loads((root/"manifest.json").read_text())
    assert manifest["protocol"]==sha(protocol) and manifest["bothTop20"] and manifest["onlyActiveVersions"]
    out=ROOT/"results"/plan["id"]
    out.mkdir(exist_ok=False)
    records=manifest["games"]
    teams=sorted({r["white"] for r in records},key=lambda k:sha256((plan["id"]+"/"+k).encode()).digest())
    heldout=set(teams[::4])
    fit=defaultdict(lambda:defaultdict(Counter))
    menus={}
    def examples(r):
        path=ROOT/r["path"]
        assert sha(path)==r["sha256"]
        return list(decisions(json.loads(path.read_text())))
    for r in records:
        if r["white"] in heldout:
            continue
        for k,a,legal in examples(r):
            assert menus.setdefault(k,legal)==legal
            fit[k][r["white"]][a]+=1
    book={}
    for k,groups in fit.items():
        weights=Counter()
        support=Counter()
        for counts in groups.values():
            for action,n in counts.items():
                weights[action]+=n/sum(counts.values())
                support[action]+=1
        weights={a:w for a,w in sorted(weights.items()) if support[a]>=2}
        if weights:
            book[k]={a:w/sum(weights.values()) for a,w in weights.items()}
    save(out/"book.json",book)
    held=[r for r in records if r["white"] in heldout]
    reached=Counter()
    available=Counter()
    actual_supported=Counter()
    start_mass=0.
    for r in held:
        for turn,(key,action,legal) in enumerate(examples(r),1):
            reached[turn]+=1
            if key in book:
                assert menus[key]==legal
                available[turn]+=1
                actual_supported[turn]+=action in book[key]
                if turn==1: start_mass+=1.-book[key].get("d7d5",0.)
    later=sum(available[i] for i in (2,3,4))/max(1,sum(reached[i] for i in (2,3,4)))
    other_start=start_mass/max(1,len(held))
    gate=len(teams)-len(heldout)>=4 and len(heldout)>=2 and len(held)>=12 and later>=.25 and other_start>=.25
    summary=dict(games=len(records),teams=len(teams),validationTeams=sorted(heldout),validationGames=len(held),
                 trainTeams=len(teams)-len(heldout),entries=len(book),reached=reached,covered=available,
                 observedMoveSupported=actual_supported,laterCoverage=later,openingAwayFromD5=other_start,
                 gatePassed=gate,bookSha256=sha(out/"book.json"),manifest=sha(root/"manifest.json"),
                 plan=sha(protocol),script=sha(Path(__file__)))
    save(out/"summary.json",summary)
    print(json.dumps(summary))


if __name__=="__main__":
    main(Path(sys.argv[1]))
