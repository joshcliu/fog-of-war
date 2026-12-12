"""Fit equal-team opening votes, then qualify them on later teams and release logs."""
from collections import Counter, defaultdict
from datetime import datetime
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from uniform_random import ObservationTracker, candidates
from referee import FowBoard, fow_moves, observation
import chess
from benchmarks.belief_value.data import read, save, sha
from benchmarks.compute_slot import compute_slot
from benchmarks.private_openings.policy import choose, history_key

PLAN = ROOT/"benchmarks/plans/local-private-opening-policy-2026-11-14-v2.json"


def decisions(frames, side):
    observations, own_moves = [], []
    tracker = ObservationTracker(side == "white")
    for ply, frame in enumerate(frames[:min(len(frames)-1,8)]):
        assert ply == frame["ply"]
        observations.append(frame[side])
        tracker.observe(observations[-1])
        if (ply % 2 == 0) != (side == "white"):
            continue
        _, moves = candidates(frame[side], side=="white", tracker.rights, tracker.previous)
        legal = {m.uci() for m in moves}
        key = history_key(side, observations, own_moves)
        actual = frames[ply+1]["move"]
        assert key is not None and actual in legal
        yield ply, key, legal, actual, observations, own_moves
        own_moves.append(actual)
        tracker.record_move(chess.Move.from_uci(actual))


def qualify(voters, exclude=None):
    eligible = [hist for team,hist in voters.items() if team!=exclude and hist.total()>=3]
    if len(eligible) < 4:
        return None
    support = Counter()
    for hist in eligible:
        for move,count in hist.items():
            support[move] += count/hist.total()/len(eligible)
    ranked = sorted(support.items(), key=lambda pair:(-pair[1],pair[0]))
    best, probability = ranked[0]
    margin = probability - (ranked[1][1] if len(ranked)>1 else 0.)
    if probability+1e-12 < .55 or margin+1e-12 < .20:
        return None
    return dict(move=best, teams=len(eligible), probability=probability, margin=margin)


def load_games(plan):
    manifest = read(ROOT/plan["manifest"])
    assert manifest["bothTop20"] and manifest["activeVersionsOnly"]
    leaderboard = read(ROOT/plan["leaderboard"])["players"][:20]
    eligible = {p["id"]:p["activeVersion"] for p in leaderboard}
    games = []
    for entry in manifest["games"]:
        path = ROOT/entry["path"]
        assert sha(path)==entry["sha256"]
        data = read(path)
        teams = {s:data[s+"PlayerId"] for s in ("white","black")}
        assert data["id"]==entry["id"]
        assert all(eligible[t]==data[s+"Version"]==entry[s+"Version"] for s,t in teams.items())
        board = FowBoard()
        for ply,frame in enumerate(data["frames"][:9]):
            if ply:
                move = chess.Move.from_uci(frame["move"])
                assert move in fow_moves(board)
                board.push(move)
            assert frame["ply"]==ply
            assert all(frame[s]==observation(board,s=="white") for s in teams)
        sequence = " ".join(frame["move"] for frame in data["frames"][1:])
        digest = hashlib.sha256(sequence.encode("ascii")).hexdigest()
        games.append((datetime.fromisoformat(data["createdAt"]),entry["id"],digest,teams,data["frames"][:9]))
    unique, seen = [], set()
    for game in sorted(games, key=lambda row:row[:2]):
        if game[2] not in seen:
            unique.append(game)
            seen.add(game[2])
    return unique


def measure(test, votes):
    breakdown = {"all":defaultdict(Counter),"later":defaultdict(Counter)}
    hits = Counter()
    for _,_,_,teams,frames in test:
        for side,team in teams.items():
            for ply,key,legal,actual,_,_ in decisions(frames,side):
                recommendation = qualify(votes.get(key,{}),exclude=team)
                for section in ["all"]+(["later"] if ply>=2 else []):
                    row=breakdown[section][team]
                    row["total"]+=1
                    if recommendation:
                        assert recommendation["move"] in legal
                        row["hits"]+=1
                        row["correct"]+=int(recommendation["move"]==actual)
                if recommendation:
                    hits[ply]+=1
    scores={}
    for key,teams in breakdown.items():
        used=[r for r in teams.values() if r["hits"]]
        scores[key]=dict(teams=len(used),hits=sum(r["hits"] for r in used), decisions=sum(r["total"] for r in teams.values()),
                         macroAgreement=sum(r["correct"]/r["hits"] for r in used)/len(used) if used else None)
    return scores, hits, breakdown


def shadow(table, population):
    result = []
    for folder in population["gameFolders"]:
        path=ROOT/folder/"replay.json"
        assert sha(path)==population["hashes"][str(path.relative_to(ROOT))]
        game=read(path)
        side=game["id"].rsplit("-",1)[1]
        events=[]
        for ply,key,legal,actual,views,own in decisions(game["frames"],side):
            proposed=choose(table,side,views,own,legal)
            if key in table:
                assert proposed==table[key]["move"] and proposed in legal
                events.append(dict(ply=ply, actual=actual, proposed=proposed))
        result.append(dict(game=game["id"],events=events,
                           firstDivergence=next((x for x in events if x["actual"]!=x["proposed"]),None)))
    assert len(result)==len({r["game"] for r in result})==72
    return result


def main():
    with compute_slot("private-history opening policy"):
        plan=read(PLAN)
        out=ROOT/plan["output"]
        out.mkdir(exist_ok=False)
        games=load_games(plan)
        cut=2*len(games)//3
        votes=defaultdict(lambda:defaultdict(Counter))
        for _,_,_,teams,frames in games[:cut]:
            for side,team in teams.items():
                for _,key,_,move,_,_ in decisions(frames,side):
                    votes[key][team][move]+=1
        table={key:value for key,teams in votes.items() if (value:=qualify(teams))}
        save(out/"opening-table.json",table)
        scores,hits,breakdown=measure(games[cut:],votes)
        rows=shadow(table,read(ROOT/plan["populationPlan"]))
        divergent=sum(bool(r["firstDivergence"]) for r in rows)
        later=sum(any(e["ply"]>=2 for e in r["events"]) for r in rows)
        teacher_pass=all(x["hits"]>=100 and x["teams"]>=6 and x["macroAgreement"]>=.55 for x in scores.values())
        levels=all(sum(hits[ply]>0 for ply in range(start,8,2))>=2 for start in (0,1))
        save(out/"team-counts.json",breakdown)
        save(out/"population.json",rows)
        save(out/"split.json",dict(train=[g[1] for g in games[:cut]],test=[g[1] for g in games[cut:]]))
        report=dict(uniqueGames=len(games),training=cut,test=len(games)-cut,keys=len(table),scores=scores,
                    hitsByPly=hits,populationDiverged=divergent,populationLater=later,
                    teacherPassed=teacher_pass and levels,populationPassed=divergent>=12 and later>=6,
                    passed=teacher_pass and levels and divergent>=12 and later>=6,
                    pins={str(p.relative_to(ROOT)):sha(p) for p in (PLAN, Path(__file__),
                          ROOT/"benchmarks/private_openings/policy.py",ROOT/plan["manifest"],
                          ROOT/plan["leaderboard"],ROOT/plan["populationPlan"],out/"split.json",out/"opening-table.json")})
        save(out/"report.json",report)
        print({k:v for k,v in report.items() if k!="pins"})


if __name__=="__main__":
    main()
