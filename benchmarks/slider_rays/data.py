"""Build counterfactual training data from authentic private views in top-team games."""
from concurrent.futures import ProcessPoolExecutor
import hashlib
from pathlib import Path
import random
import sys

import chess
import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
from referee import FowBoard, fow_moves, observation
from uniform_random import ObservationTracker, candidates
from benchmarks.slider_rays.features import PrivateMemory, truth_labels
from benchmarks.submission_composition.study import read, sha

PUBLIC = ROOT/"data/public-top20-2026-11-13-v3"


def digest(sequence):
    return hashlib.sha256(" ".join(sequence).encode()).hexdigest()


def game_data(task):
    row, teams = task
    path = ROOT/row["path"]
    assert sha(path)==row["sha256"]
    game=read(path)
    for field in ("id","rulesVersion","whiteVersion","blackVersion","whitePlayerId","blackPlayerId"):
        assert game[field]==row[field]
    for seat in ("white","black"):
        assert teams[row[seat+"PlayerId"]]==row[seat+"Version"]
    frames=game["frames"]
    actions=[f["move"] for f in frames[1:]]
    full, prefix=digest(actions), digest(actions[:12])
    decile=int(prefix[:8],16)%10
    split="test" if decile==9 else "validation" if decile==8 else "training"
    game_seed=int(digest([row["id"]])[:16],16)
    offset=game_seed%3
    board=FowBoard()
    trackers={white:ObservationTracker(white) for white in (True,False)}
    memories={white:PrivateMemory(white) for white in trackers}
    packed, locations, labels=[], [], []
    for ply,(frame,played) in enumerate(zip(frames,actions)):
        assert frame["ply"]==ply
        for white, mem in memories.items():
            view=frame["white" if white else "black"]
            mem.observe(view)
            trackers[white].observe(view)
        side=board.turn
        if (ply//2)%3==offset:
            mem,track=memories[side],trackers[side]
            assert mem.view==observation(board,side)
            _, offered=candidates(mem.view,side,track.rights,track.previous)
            assert set(offered)==set(fow_moves(board))
            ownking=mem.view.index("K" if side else "k")
            rng=random.Random(game_seed ^ (ply<<17))
            for is_king in (True,False):
                group=sorted((m.uci() for m in offered if (m.from_square==ownking)==is_king))
                for uci in rng.sample(group,min(len(group),2)):
                    state, squares=mem.encode(uci)
                    board.push_uci(uci)
                    # Own pieces and the new king square must agree with the rules.
                    assert board.king(side)^mem.flip==int(squares[2])
                    y=truth_labels(board,side)
                    board.pop()
                    packed.append(state)
                    locations.append(squares)
                    labels.append(y)
        trackers[side].record_move(chess.Move.from_uci(played))
        board.push_uci(played)
    return (row["id"],full,prefix,split,np.asarray(packed,dtype=np.uint8).reshape(-1,3,64),
            np.asarray(locations,dtype=np.uint8).reshape(-1,3),np.asarray(labels,dtype=np.uint8).reshape(-1,10))


def dataset():
    spec=read(PUBLIC/"plan.json")
    manifest=read(PUBLIC/"manifest.json")
    assert spec["bothTop20"] and manifest["publicOnly"] and manifest["bothTop20"] and manifest["activeVersionsOnly"]
    assert sha(PUBLIC/"plan.json")==manifest["planSha256"] and sha(PUBLIC/"leaderboard.json")==spec["leaderboardSha256"]
    teams={r["id"]:r["activeVersion"] for r in spec["teams"] if r["rank"]<=20}
    assert len(teams)==20
    collection={k:([],[],[]) for k in ("training","validation","test")}
    receipts=[]
    seen=set()
    groups={}
    jobs=[(r,teams) for r in sorted(manifest["games"],key=lambda r:r["id"])]
    with ProcessPoolExecutor(12) as pool:
        for gid,full,prefix,split,x,loc,y in pool.map(game_data,jobs,chunksize=4):
            if full in seen:
                continue
            seen.add(full)
            assert groups.setdefault(prefix,split)==split
            start=sum(len(prev) for prev in collection[split][2])
            receipts.append(dict(id=gid,trajectory=full,prefix=prefix,split=split,start=start,rows=len(y)))
            for parts,array in zip(collection[split],(x,loc,y)):
                parts.append(array)
    arrays={s:tuple(np.concatenate(parts) for parts in columns) for s,columns in collection.items()}
    return arrays,receipts
