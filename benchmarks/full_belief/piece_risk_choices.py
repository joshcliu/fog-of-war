"""Seal frozen-v5 sampled and full-belief forecasts, then grade post hoc on referee layouts."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import chess
from referee import FowBoard, fow_moves
from benchmarks.compute_slot import compute_slot
from benchmarks.full_belief.grade_world_masks import referee_counts
from benchmarks.full_belief.grade_packed_masks import PackedIndex
from benchmarks.full_belief.world_masks import Library, WorldIndex
from benchmarks.submission_composition.study import read, save, sha

HERE = Path(__file__).parent
DESIGN = HERE/"piece_risk_choices_design.json"
VALUE = np.array([0,0,3,3,5,9,0])


def moving_men(own, move):
    roles = list(own)
    a,b = move.from_square,move.to_square
    piece = roles[a]
    roles[a],roles[b] = 0,move.promotion or piece
    if piece == chess.KING and abs(a-b)==2:
        right = b>a
        roles[a+(3 if right else -4)] = 0
        roles[a+(1 if right else -1)] = chess.ROOK
    return roles


def predict(index, moves, native, values):
    n = index.all.bit_count()
    counts = index.counts(moves)
    data, risk, king, targets = [], [], [], []
    for i,key in enumerate(moves):
        move = chess.Move.from_uci(key)
        roles = moving_men(index.own,move)
        pieces = np.flatnonzero(VALUE[roles]).tolist()
        data.append(counts[i,pieces,:].tolist())
        targets.append(pieces)
        risk.append(float(VALUE[roles] @ counts[i,:,1]) / n)
        king.append(int(counts[i,roles.index(chess.KING),0]))
    incumbent = moves.index(native)
    choice = incumbent
    if native in values and not any(index.sets[chess.KING][chess.Move.from_uci(m).to_square] for m in moves):
        eligible = [i for i,m in enumerate(moves) if m in values and values[m] >= values[native]-.03 and
                    king[i]<=king[incumbent] and risk[i]+1 <= risk[incumbent]]
        if eligible:
            choice=min(eligible,key=lambda i:(risk[i], -values[moves[i]], moves[i]))
    return dict(n=n,counts=data,choice=choice,targets=targets)


def seal(plan, out):
    source = ROOT/plan["source"]
    packed = ROOT/plan["maskStudy"]
    mask_plan=read(HERE/"packed_masks_design.json")
    path=ROOT/".build"/mask_plan["id"]/"native"
    assert sha(next((path/"fow_rust").glob("*.so"))) == read(packed/"build.json")["native"]
    sys.path.insert(0,str(path))
    import fow_rust
    parent = ROOT/mask_plan["parent"]
    lib = Library(parent/"world-masks.so")
    pins, dropped, rows = {},Counter(),[]
    for case in read(source/"protocol.json")["cases"]:
        capture = source/case["id"]/"capture.json"
        game = ROOT/case["game"]
        log = game/"candidate.jsonl"
        pins[str(log.relative_to(ROOT))]=sha(log)
        pins[str(capture.relative_to(ROOT))]=sha(capture)
        trace={r["ply"]:r for r in map(json.loads,log.read_text().splitlines())}
        for s in read(capture):
            p=s["ply"]
            row=trace[p]
            roots=row["roots"]
            if not s["size"] or not roots or not s["matchesRecordedWork"]:
                dropped["empty full" if not s["size"] else "empty roots" if not roots else "work mismatch"]+=1
                continue
            pool=capture.parent/s["pool"]
            assert sha(pool)==s["sha256"] and len(roots)==s["supportedLiveDraw"]
            pins[str(pool.relative_to(ROOT))]=sha(pool)
            with gzip.open(pool,"rt") as f:
                fens=f.read().splitlines()
            assert set(roots)<=set(fens)
            state=fow_rust.BoundedBelief(fens,case["color"]=="white",262144,1)
            assert state.size()==s["size"]
            full=PackedIndex(state.current_attack_planes(0,state.stats()[5],1.))
            moves=s["moves"]
            played=row["move"]
            values=(row.get("kingGuard") or {}).get("values") or row.get("values") or {}
            values={m:v for m,v in values.items() if isinstance(v,(int,float)) and np.isfinite(v)}
            root_pred=predict(WorldIndex(lib,roots),moves,played,values)
            full_pred=predict(full,moves,played,values)
            assert root_pred["targets"]==full_pred["targets"]
            rows.append(dict(case=case["id"],seed=case["seed"],game=case["game"],ply=p,moves=moves,
                             native=moves.index(played),roots=root_pred,full=full_pred,
                             searchValueAvailable=played in values))
    save(out/"forecasts.json",rows)
    save(out/"seal.json",dict(forecasts=sha(out/"forecasts.json"),protocol=sha(DESIGN),
                              code=sha(Path(__file__)),pins=pins,dropped=dropped))


def paired(rows,names):
    groups=defaultdict(list)
    for row in rows:
        groups[row["seed"]].append([row[k] for k in names])
    array=np.stack([np.mean(values,axis=0) for values in groups.values()])
    idx=np.random.default_rng(57382177).integers(len(array),size=(20000,len(array)))
    return dict(zip(names,[dict(mean=float(m),ci95=i.tolist()) for m,i in zip(
        array.mean(axis=0),np.quantile(array[idx].mean(axis=1),[.025,.975],axis=0).T)]))


def grade(out):
    frozen=read(out/"seal.json")
    assert frozen["forecasts"]==sha(out/"forecasts.json") and frozen["code"]==sha(Path(__file__))
    rows=[]
    for row in read(out/"forecasts.json"):
        moves=row["moves"]
        native=row["native"]
        frames=read(ROOT/row["game"]/"replay.json")["frames"]
        board=FowBoard()
        for f in frames[1:row["ply"]+1]:board.push_uci(f["move"])
        assert moves[native]==frames[row["ply"]+1]["move"] and set(moves)=={m.uci() for m in fow_moves(board)}
        rates=referee_counts([board.fen(en_passant="fen")],moves)
        own=[(board.piece_type_at(s) or 0) if board.color_at(s)==board.turn else 0 for s in chess.SQUARES]
        hazard=[];king=[];stats={}
        for i,m in enumerate(moves):
            roles=moving_men(own,chess.Move.from_uci(m))
            targets=np.flatnonzero(VALUE[roles]).tolist()
            assert targets==row["full"]["targets"][i]
            hazard.append(float(VALUE[roles] @ rates[i,:,1]))
            king.append(int(rates[i,roles.index(chess.KING),0]))
        # Positions without any major/minor piece carry no piece-risk forecast.
        if not row["full"]["targets"][native]:
            continue
        for method in ("roots","full"):
            pred=row[method]
            errors=[(np.asarray(counts,dtype=float).reshape(-1,2)/pred["n"]-rates[i,targets,:])**2
                    for i,(counts,targets) in enumerate(zip(pred["counts"],pred["targets"]))]
            all_errors=np.vstack(errors).mean(axis=0)
            played=errors[native].mean(axis=0)
            stats[method]=dict(allAttack=float(all_errors[0]),allUndefended=float(all_errors[1]),
                               playedAttack=float(played[0]),playedUndefended=float(played[1]))
        picked=row["full"]["choice"]
        rows.append(dict(case=row["case"],seed=row["seed"],ply=row["ply"],moves=len(moves),
                     value=row["searchValueAvailable"],native=moves[native],full=moves[picked],
                     roots=moves[row["roots"]["choice"]],fullAvoided=hazard[native]-hazard[picked],
                     additionalKingExposures=int(king[picked]>king[native]),**{k:stats["roots"][k]-stats["full"][k]
                     for k in stats["roots"]}))
    assert rows
    metric=paired(rows,["allAttack","allUndefended","playedAttack","playedUndefended","fullAvoided"])
    switches=sum(r["native"]!=r["full"] for r in rows)
    extra=sum(r["additionalKingExposures"] for r in rows)
    passed=metric["allUndefended"]["ci95"][0]>0 and switches>=4 and metric["fullAvoided"]["mean"]>0 and extra==0
    summary=dict(positions=len(rows),families=len({r["seed"] for r in rows}),menuMoves=sum(r["moves"] for r in rows),
                 valueAvailable=sum(r["value"] for r in rows),fullSwitches=switches,
                 rootSwitches=sum(r["native"]!=r["roots"] for r in rows),
                 choiceDisagrees=sum(r["full"]!=r["roots"] for r in rows),extraKingExposures=extra,
                 paired=metric,qualifiedForFreshInterventions=passed,seal=sha(out/"seal.json"))
    save(out/"decisions.json",rows)
    save(out/"review.json",summary)
    print(json.dumps(summary))


if __name__=="__main__":
    with compute_slot("private full-belief piece-risk decision audit"):
        plan=read(DESIGN)
        out=ROOT/"results"/plan["id"]
        out.mkdir(exist_ok=False)
        seal(plan,out)
        grade(out)
