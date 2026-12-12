"""Fit conditional development moves on the same opening that v7 actually plays."""
from collections import Counter, defaultdict
from hashlib import sha256
import gzip
import json
from pathlib import Path
from statistics import mean

from benchmarks.greek_gift_model.black_repertoire import BlackRepertoire
from benchmarks.greek_gift_model.qualify_black_repertoire import HERE, ROOT, black_turns
from benchmarks.greek_gift_model.prepare_defense import compute_slot, hash_file, read, save
from benchmarks.v7_opening_clocks.field_profiles import ARCHIVE
from benchmarks.v7_opening_clocks.phase_profile import MATCH

DESIGN=HERE/"native_line_teachers_protocol.json"


def probabilities(by_teacher):
    probs = Counter()
    for counts in by_teacher.values():
        n=sum(counts.values())
        for move, count in counts.items():
            probs[move] += count/n/len(by_teacher)
    return probs


def reach(table, folder):
    spec=read(folder/"spec.json")
    assert spec["color"]=="black"
    with gzip.open(folder/"replay.json.gz","rt") as f:
        game=json.load(f)
    with gzip.open(folder/"black.jsonl.gz","rt") as f:
        native=[json.loads(l) for l in f]
    policy=BlackRepertoire(table)
    trace=[]
    for i,(key,views,legal,accepted) in enumerate(black_turns(game),1):
        if i>len(native):
            assert i==(len(game["frames"])-1)//2
            break
        n=native[i-1]
        assert n["decision"]==i and n["move"]==accepted
        choice, row=policy.propose(views,accepted,n["decisionSource"])
        assert row["openingKey"]==key and choice in legal
        trace.append(dict(turn=i, native=accepted, decision=choice, reason=row["bookReason"],key=key))
        if choice!=accepted:
            break
        policy.record(accepted)
    return dict(game=spec["id"], trace=trace)


def exposure(rows):
    hits=[turn for r in rows for turn in r["trace"] if turn["native"]!=turn["decision"]]
    return dict(games=len(rows),switches=len(hits),differentKeys=len({turn["key"] for turn in hits}),
                byTurn=Counter(turn["turn"] for turn in hits))


def main():
    out=ROOT/"results"/read(DESIGN)["id"]
    out.mkdir(exist_ok=True)
    plan=read(ARCHIVE/"plan.json")
    manifest=read(ARCHIVE/"manifest.json")
    assert hash_file(ARCHIVE/"plan.json")==manifest["planSha256"]
    peers={r["id"]:r for r in plan["teams"]}
    order=sorted(peers,key=lambda team:sha256(("shared-d5-teachers-247228-v1"+team).encode()).digest())
    train=set(order[:14]);holdout=set(order[14:])
    assert len(holdout)==6 and not train&holdout
    grouped=defaultdict(lambda:defaultdict(Counter));pool=defaultdict(lambda:defaultdict(Counter))
    teams=defaultdict(set); menus={}; test=[]; game_counts=Counter(); seen=set()
    for ref in manifest["games"]:
        assert ref["id"] not in seen
        seen.add(ref["id"])
        path=ROOT/ref["path"]
        assert hash_file(path)==ref["sha256"]
        g=read(path)
        assert g["id"]==ref["id"]
        teacher,opponent=g["blackPlayerId"],g["whitePlayerId"]
        assert peers[teacher]["activeVersion"]==g["blackVersion"] and peers[opponent]["activeVersion"]==g["whiteVersion"]
        if peers[teacher]["rank"]>10 or g["timeControl"]!={"baseSeconds":180,"incrementSeconds":2}:
            continue
        if len(g["frames"])<3 or g["frames"][2]["move"]!="d7d5":
            continue
        split="train" if opponent in train else "test"
        game_counts[split]+=1
        for turn,(key,_,legal,action) in enumerate(black_turns(g),1):
            if turn==1:
                continue
            if split=="train":
                grouped[key][teacher][action]+=1; pool[turn][teacher][action]+=1
                teams[key].add(opponent)
                assert menus.setdefault(key,legal)==legal and action in legal
            else:
                test.append((g["id"],opponent,key,legal,turn,action))
    table={}
    for key,counts in grouped.items():
        if len(counts)<2 or len(teams[key])<3:
            continue
        ranking=probabilities(counts)
        move,mass=ranking.most_common(1)[0]
        n=sum(sum(c.values()) for c in counts.values())
        supporters=sum(c[move]>0 for c in counts.values())
        if n>=8 and mass>=.7 and supporters>=2:
            assert move in menus[key]
            table[key]=dict(move=move,total=n,teacherMass=mass,teachers=len(counts),opponents=len(teams[key]))
    by_turn={turn:probabilities(by_t) for turn,by_t in pool.items()}
    covered=[]; scores=defaultdict(lambda:defaultdict(list))
    for gid,opponent,key,legal,turn,action in test:
        if key not in table:
            continue
        choice=table[key]["move"]
        assert choice in legal and menus[key]==legal
        ranking=by_turn[turn]
        fallback=next((m for m,_ in sorted(ranking.items(),key=lambda x:(-x[1],x[0])) if m in legal),None)
        scores[opponent][gid].append((float(choice==action),float(fallback==action)))
        covered.append(dict(game=gid, opponent=opponent, key=key, teacher=action, predicted=choice, comparator=fallback))
    exact=[mean(mean(mean(row[i] for row in vals) for vals in by_game.values()) for by_game in scores.values())
           if scores else None for i in (0,1)]
    actual=[]
    for spec in read(MATCH/"match-roster.json"):
        if spec["color"]=="black":
            path=MATCH/"match"/spec["id"]
            assert "FOW_TACTICAL32=tactical" in read(path/"receipt.json")["commands"][1]
            actual.append(reach(table,path))
    assert len(actual)==100
    used=exposure(actual)
    more={}
    clock=ROOT/"results/sketch5-v7-fitted-clock-reserve-2026-11-22-v3/match"
    for p in sorted(clock.glob("*/audited.json")):
        spec=read(p.parent/"spec.json");opp=spec["opponent"]
        if spec["arm"]=="off" and spec["color"]=="black" and opp in ("v4","v7"):
            more.setdefault(opp,[]).append(reach(table,p.parent))
    fit_pass=bool(len(covered)>=30 and len(scores)>=4 and exact[0]>=.65 and exact[0]-exact[1]>=.05)
    exposure_pass=used["switches"]>=10 and used["differentKeys"]>=3
    report=dict(protocol=hash_file(DESIGN),source=hash_file(ARCHIVE/"manifest.json"),teacherGames=game_counts,trainedKeys=len(table),
        evaluation=dict(covered=len(covered),turns=len(test),opponents=len(scores),accuracy=exact[0],comparator=exact[1]),
        primaryExposure=used, otherExposure={opp:exposure(rs) for opp,rs in more.items()}, fitPass=fit_pass,
        exposurePass=exposure_pass, advance=fit_pass and exposure_pass)
    save(out/"teacher-table.json",table);save(out/"validation.json",covered)
    save(out/"exposure.json",dict(v6=actual,**more));save(out/"report.json",report)
    print(json.dumps(report,indent=2))


if __name__=="__main__":
    with compute_slot("Learn follow-ups from strong teams on the opening v7 naturally reaches"):
        main()
