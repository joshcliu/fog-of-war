"""Measure recurrence of Greek Gift's own lines and their out-of-team predictability."""
from collections import Counter, defaultdict
from hashlib import sha256
from benchmarks.public_policy.private_stream import Stream
from benchmarks.greek_gift_model.opening_book import OpeningBook
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ARCHIVE = ROOT/"results/local-v7-greek-connected-book-2026-11-22-v1/version30.json"
META = ROOT/"data/public-top30-greek-gift-month-2026-11-21-v1/selection.json"
INPUTS = Path(__file__).with_name("prepared_position_inputs.json")
REPORT = ROOT/"results/local-v7-opening-repertoire-breadth-2026-11-22-v1.json"


def private_menus(games):
    manifest=json.loads((META.parent/"manifest.json").read_bytes())
    files={f["id"]:f for f in manifest["games"]}
    menus={}
    for g in games:
        record=files[g["id"]]
        raw=(ROOT/record["path"]).read_bytes()
        assert sha256(raw).hexdigest()==record["sha256"]
        frames=json.loads(raw)["frames"]
        side=g["side"]
        stream=Stream(side)
        prefix=OpeningBook({},side,0)
        for i,r in enumerate(g["rows"]):
            ply=int(side=="black")+2*i
            views=[f[side] for f in frames[max(0,ply-1):ply+1]]
            assert prefix.observe(views)==r["key"]
            for v in views:
                obs=stream.observe(v,180.)
            legal=frozenset(obs["legal"])
            assert menus.setdefault(r["key"],legal)==legal and r["action"] in legal
            stream.record(r["action"])
            prefix.commit(r["action"])
    return menus


def audit(games, meta, keys):
    menus=private_menus(games)
    team = {g["id"]:meta[g["id"]]["black" if g["side"]=="white" else "white"] for g in games}
    rows = []
    reached = {}
    for side in ("white", "black"):
        pool = [g for g in games if g["side"]==side]
        reached[side] = dict(games=len(pool), preparedCases=sum(any(r["key"] in keys for r in g["rows"]) for g in pool))
        for turn in (1,2,3,4,5,6,8):
            eligible = [g for g in pool if len(g["rows"])>=turn]
            sequences = Counter()
            distribution = defaultdict(Counter)
            own_team = defaultdict(Counter)
            by_path = defaultdict(Counter)
            by_path_team = defaultdict(Counter)
            for g in eligible:
                observations = g["rows"][:turn]
                path = tuple(r["action"] for r in observations)
                sequences[path]+=1
                key, move = observations[-1]["key"], observations[-1]["action"]
                distribution[key][move]+=1
                own_team[team[g["id"]],key][move]+=1
                by_path[path[:-1]][move]+=1
                by_path_team[team[g["id"]],path[:-1]][move]+=1
            correct=covered=path_correct=0
            for g in eligible:
                last = g["rows"][turn-1]
                k=last["key"]
                other = distribution[k] - own_team[team[g["id"]],k]
                if other:
                    path=tuple(r["action"] for r in g["rows"][:turn-1])
                    alternatives=by_path[path]-by_path_team[team[g["id"]],path]
                    legal=[m for m in alternatives if m in menus[k]]
                    assert legal
                    guess=min(legal,key=lambda m:(-alternatives[m],m))
                    path_correct+=guess==last["action"]
                    covered+=1
                    predictions=sorted(other,key=lambda m:(-other[m],m))
                    correct+=predictions[0]==last["action"]
            n80=0
            running=0
            for _,n in sequences.most_common():
                running+=n
                n80+=1
                if 5*running>=4*len(eligible):break
            top=sequences.most_common(3)
            rows.append(dict(side=side,turn=turn,games=len(eligible),ownLines=len(sequences),privateHistories=len(distribution),
                             topThreeGames=sum(n for _,n in top),modalOwnLine=list(top[0][0]),modalOwnLineGames=top[0][1],
                             linesCovering80Percent=n80,otherTeamCovered=covered,otherTeamModalCorrect=correct,ownPathModalCorrectSameCases=path_correct))
    return dict(archiveGames=len(games),opponentTeams=len(set(team.values())),coverage=reached,rows=rows)


if __name__=="__main__":
    games=json.loads(ARCHIVE.read_bytes())
    meta={m["id"]:m for m in json.loads(META.read_bytes())}
    assert len(games)==len({g["id"] for g in games})==508
    result=audit(games,meta,{c["key"] for c in json.loads(INPUTS.read_bytes())})
    REPORT.write_text(json.dumps(result,indent=2)+"\n")
