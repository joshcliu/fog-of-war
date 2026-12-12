"""Independent full-information joins, executed after the private process exits."""
import collections
import subprocess

import numpy as np
from runtime import TURNS,parse_board

METRICS=("exact_board","placement","king_covered","king_mass","threat_brier",
         "threat_sensitivity","false_alarm_rate","recorded_move_risk")


def placement(fen):
    return fen.split()[0].replace("~","")


def expand_placement(fen):
    ranks=placement(fen).split("/")
    return "".join("".join("-"*int(c) if c.isdigit() else c for c in rank) for rank in reversed(ranks))


def score_arm(roots,truth,played):
    eligible=truth["legal"];lethal=set(truth["unsafe"])
    risks={m:0. for m in eligible}
    support={m:0. for m in eligible}
    for root in roots:
        for m in root["legal"]:
            if m in support: support[m]+=root["mass"]
        for m in root["unsafe"]:
            if m in risks: risks[m]+=root["mass"]
    # A hidden en-passant fact can change a particular move's legality across
    # worlds despite matching private observations. Condition on that action
    # being legal; a draw with no supporting root issues a neutral 0.5 prediction.
    for m in risks:
        risks[m]=risks[m]/support[m] if support[m]>0 else .5
    positives=[m for m in eligible if m in lethal]
    negatives=[m for m in eligible if m not in lethal]
    return {"exact_board":float(any(b["fen"]==truth["fen"] for b in roots)),
            "placement":float(any(placement(b["fen"])==placement(truth["fen"]) for b in roots)),
            "king_covered":float(any(b["king"]==truth["king"] for b in roots)),
            "king_mass":sum(b["mass"] for b in roots if b["king"]==truth["king"]),
            "threat_brier":np.mean([(risks[m]-(m in lethal))**2 for m in eligible]),
            "threat_sensitivity":np.mean([risks[m]>=.1 for m in positives]) if positives else None,
            "false_alarm_rate":np.mean([risks[m]>=.1 for m in negatives]) if negatives else None,
            "recorded_move_risk":risks[played],"unsupported_actions":sum(x==0 for x in support.values()),
            "partial_legal_support_actions":sum(0<x<.99999 for x in support.values()),"lethal_actions":len(positives),"safe_actions":len(negatives)}


def grade_game(exe,game,prediction):
    samples=prediction["samples"]
    if not samples:
        return []
    side=game["studyObserver"]
    commands=["MOVES "+" ".join(game["moves"][:row["ply"]]) for row in samples]
    oracle=subprocess.run([str(exe),"--audit",side[0]],input="\n".join(commands)+"\n",
                          capture_output=True,text=True,check=True)
    rows=oracle.stdout.splitlines()
    if len(rows)!=len(samples):
        raise RuntimeError(f"Audit oracle returned {len(rows)} for {len(samples)} samples")
    out=[]
    for raw,pred in zip(rows,samples):
        truth=parse_board(raw,False); ply=pred["ply"]
        if expand_placement(truth["fen"])!=game["frames"][ply]["board"]:
            raise RuntimeError(f"Truth placement mismatch at {game['key']}:{ply}")
        played=game["moves"][ply]
        if played not in truth["legal"]:
            raise ValueError("Recorded move missing from audit legal set")
        stats=pred["stats"]
        baseline={"key":game["key"],"panel":game["panel"],"pair":game["pair"],"color":side,
                  "turn":pred["turn"],"reachable":True,"available":stats["available"],
                  "parents":stats["parents"],"refined":stats["refined"],"rescored":stats["rescored"],
                  "identicalParents":stats.get("identicalParents",0),
                  "modelWallSeconds":stats["modelWallSeconds"],"kernelWallSeconds":pred["kernelWallSeconds"],
                  "stockRostersDiffer":set(b["fen"] for b in pred["stock"])!=set(b["fen"] for b in pred["learned"]),
                  "true_legal":len(truth["legal"]),"true_unsafe":len(truth["unsafe"]),
                  "real_move_unsafe":played in truth["unsafe"]}
        if stats["available"]:
            for arm in ("stock","learned"):
                baseline[arm]=score_arm(pred[arm],truth,played)
        out.append(baseline)
    return out


def summarize(records,game_meta):
    observed=[r for r in records if r["available"]]
    def valid(v):
        return v is not None and np.isfinite(v)
    def metrics(sub,draws=5000):
        if not sub: return {}
        bygame=collections.defaultdict(list)
        for row in sub:
            bygame[row["key"]].append(row)
        panels=sorted({r["panel"] for r in game_meta})
        # Resample each opponent's matched opening seed, keeping both colors;
        # each game's position mean gets equal weight among games at risk.
        bootstrap={}
        for op in panels:
            keys=sorted({r["pair"] for r in game_meta if r["panel"]==op})
            rng=np.random.default_rng(2026120313+panels.index(op))
            bootstrap[op]=(keys,rng.integers(len(keys),size=(draws,len(keys))))
        result={}
        for m in METRICS:
            gs=[]
            for key,rows in bygame.items():
                eligible=[r for r in rows if valid(r["stock"][m]) and valid(r["learned"][m])]
                if eligible:
                    gs.append((rows[0]["panel"],rows[0]["pair"],np.mean([r["stock"][m] for r in eligible]),
                               np.mean([r["learned"][m] for r in eligible])))
            if not gs:
                continue
            weighted=[]; bs=[]
            for op,(keys,ix) in bootstrap.items():
                table=np.zeros((len(keys),3))
                for name,pair,stock,new in gs:
                    if name==op: table[keys.index(pair)]+=[stock,new,1.]
                if table[:,2].sum():
                    weighted.append(table[:,:2].sum(0)/table[:,2].sum())
                    sampled=table[ix].sum(1)
                    bs.append(np.divide(sampled[:,1]-sampled[:,0],sampled[:,2],out=np.full(draws,np.nan),where=sampled[:,2]>0))
            score=np.mean(weighted,axis=0);rep=np.mean(bs,axis=0);rep=rep[np.isfinite(rep)]
            result[m]={"stock":float(score[0]),"learned":float(score[1]),"delta":float(score[1]-score[0]),
                       "ci95":np.quantile(rep,[.025,.975]).tolist() if len(rep) else None,
                       "games":len(gs),"blocks":len({(o,p) for o,p,_,_ in gs}),"panels":len(weighted)}
        return result
    all_scores=metrics(observed)
    active=[r for r in observed if r["rescored"]>0]
    def timing(name):
        vals=[r[name] for r in active]
        return None if not vals else {"n":len(vals),"median":float(np.median(vals)),"p95":float(np.quantile(vals,.95)),"max":max(vals)}
    counts={"games":len(game_meta),"scheduled":len(game_meta)*len(TURNS),"reached":len(records),"rosters_available":len(observed),
            "early_game_end":len(game_meta)*len(TURNS)-len(records),"unavailable_on_arrival":len(records)-len(observed),
            "any_rescored":len(active),"changed_rosters":sum(r["stockRostersDiffer"] for r in observed),
            "positions_with_true_lethal_action":sum(r["true_unsafe"]>0 for r in observed),
            "legal_own_actions":sum(r["true_legal"] for r in observed),"true_lethal_actions":sum(r["true_unsafe"] for r in observed),
            "safe_actions":sum(r["true_legal"]-r["true_unsafe"] for r in observed)}
    for arm in ("stock","learned"):
        counts[arm+"_unsupported_actions"]=sum(r[arm]["unsupported_actions"] for r in observed)
        counts[arm+"_partial_legal_support_actions"]=sum(r[arm]["partial_legal_support_actions"] for r in observed)
    gate={}
    if all(k in all_scores for k in ("exact_board","threat_brier","king_mass","false_alarm_rate","threat_sensitivity")):
        for name in ("exact_board","threat_brier","false_alarm_rate","threat_sensitivity"):
            gate[name+"_support"]=all_scores[name]["blocks"]>=8 and all_scores[name]["panels"]==2
        gate["evidence_of_gain"]=(all_scores["exact_board"]["ci95"][0]>0 or all_scores["threat_brier"]["ci95"][1]<0)
        gate["material_regression_bounds"]=(all_scores["exact_board"]["delta"]>=-.01 and all_scores["king_mass"]["delta"]>=-.01
                                            and all_scores["threat_brier"]["delta"]<=.005
                                            and all_scores["false_alarm_rate"]["delta"]<=.01)
        gate["cpu_budget"]=bool(active and timing("modelWallSeconds")["p95"]<=.100)
    return {"counts":counts,"all_paired_available":all_scores,
            "intention_to_replay_exact_board_delta":sum(r["learned"]["exact_board"]-r["stock"]["exact_board"] for r in observed)/len(records) if records else None,
            "by_turn":{str(t):{"scheduled":len(game_meta),"reached":sum(r["turn"]==t for r in records),
                                "available":sum(r["turn"]==t for r in observed),
                                "scores":metrics([r for r in observed if r["turn"]==t],1000)} for t in TURNS},
            "by_panel":{op:metrics([r for r in observed if r["panel"]==op],1000) for op in sorted({r["panel"] for r in game_meta})},
            "over_128_parent_boards":metrics([r for r in observed if r["parents"]>128],1000),
            "selected_64_parents":metrics([r for r in observed if r["rescored"]==64],1000),
            "round_trip_wall_seconds":timing("modelWallSeconds"),"feature_and_model_cpu_wall_seconds":timing("kernelWallSeconds"),
            "qualify_for_recursive_replay":bool(gate and all(gate.values())),"gate":gate}
