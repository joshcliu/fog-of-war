"""Independently audit paired branches and check whether a move preference repeats."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT),str(ROOT/"vendor/mit-starter")]
import chess
from referee import observation
from benchmarks.branch_iteration.audit_planner_returns import wire_check
from benchmarks.compute_slot import compute_slot
from benchmarks.correction_returns.branch import position
from benchmarks.plan_returns.hybrid_intervention_study import check_hybrid_history
from benchmarks.plan_returns.on_policy_distillation import components,opening_hash
from benchmarks.submission_composition.study import read,save,sha


def describe(plan,root,case,table):
    inputs = ROOT/plan["discovery"]/case["id"]
    private = read(inputs/(case["side"]+"-private.json"))
    proposals = read(inputs/"proposals.json")["scores"]
    base,_,_,_ = position(plan,case)
    assert observation(base,base.turn)==private["observations"][-1]
    alternatives = []
    for action,move in enumerate(case["actions"]):
        uci = chess.Move.from_uci(move)
        ends = []
        for rep in (0,1):
            points,index,_ = table[(case["index"],rep,action)]
            folder = root/f"branch-{index:04d}"
            board = base.copy()
            last_view = None
            for line in (folder/"moves.jsonl").open():
                last_view = observation(board,board.turn)
                final = json.loads(line)["move"]
                board.push_uci(final)
            result = read(folder/"result.json")
            last = dict(move=final,side="black" if board.turn else "white")
            if result["reason"]=="King capturable":
                king = board.king(not board.turn)
                last.update(king=chess.square_name(king),attackers=[dict(square=chess.square_name(s),
                    piece=board.piece_at(s).symbol(),visibleBeforeLastMove=last_view[s]!="?") for s in board.attackers(board.turn,king)])
            ends.append(dict(branch=index,repeat=rep,points=points,suffixPlies=result["plies"],reason=result["reason"],last=last))
        alternatives.append(dict(move=move,fromSeen=private["observations"][-1][uci.from_square],toSeen=private["observations"][-1][uci.to_square],
            nativePolicy=proposals["nativePolicy"].get(move,0.),sampledRisk=proposals["sampledRisk"][move],
            estimatedPoints=proposals["combined"][move],continuations=ends))
    return dict(origin=case["id"],focal=case["side"],ply=case["ply"],opponent=case["opponent"],alternatives=alternatives)


def main():
    protocol = ROOT/"benchmarks/plans/hybrid-return-replication-audit-2026-11-16-v1.json"
    name = read(protocol)["study"]
    root = ROOT/"results"/name
    plan = read(root/"protocol.json")
    assert plan==read(ROOT/"benchmarks/plans"/(name+".json"))
    completed = read(root/"review.json")
    assert read(ROOT/"results/remote-jobs"/name/"state.json")["exitCode"]==0
    with compute_slot("audit on-policy terminal interventions"):
        out = ROOT/"results/local-hybrid-return-review-2026-11-16-v1"
        out.mkdir(exist_ok=False)
        table = {}
        plies = Counter()
        checked = 0
        for job in plan["jobs"]:
            case = plan["cases"][str(job["parent"])]
            branch = root/f"branch-{job['index']:04d}"
            plies.update(wire_check(plan,root,job))
            checked += check_hybrid_history(branch/case["side"])
            result = read(branch/"result.json")
            pts = {"1-0":float(case["side"]=="white"),"0-1":float(case["side"]=="black"),"1/2-1/2":.5}
            key = (case["index"],job["repeat"],job["action"])
            assert key not in table and job["opponent"]==case["opponent"]
            table[key] = (pts[result["result"]],job["index"],result["receipt"])
        assert len(table)==completed["branches"]==192
        scores = {}
        examples = []
        families = []
        for case in plan["cases"].values():
            prefix = read(ROOT/plan["discovery"]/case["id"]/"prefix.json")
            families.append(dict(seed=case["originSeed"],opening=opening_hash([m["move"] for m in prefix])))
        for defender in ("release","misty-resolve"):
            summary = Counter()
            choices = []
            for c in plan["cases"].values():
                if c["opponent"]!=defender:
                    continue
                native = []
                hybrid = []
                for rep in (0,1):
                    a,b = [table[(c["index"],rep,i)] for i in (0,1)]
                    assert a[2]==b[2]
                    native.append(a[0]);hybrid.append(b[0])
                delta = [b-a for a,b in zip(native,hybrid)]
                summary.update(dict(nativePoints=sum(native),hybridPoints=sum(hybrid),pairs=2,
                    chooseOnOtherRepeat=sum(hybrid[i] if delta[1-i]>0 else native[i] for i in (0,1)),
                    sameRepeatHindsightCeiling=sum(map(max,zip(native,hybrid))),
                    repeatedHybridAdvantage=int(min(delta)>0),repeatedNativeAdvantage=int(max(delta)<0),
                    strictSignFlips=int(delta[0]*delta[1]<0),atLeastOneTiedRepeat=int(0 in delta)))
                choices.append((sum(delta),c))
            assert summary["nativePoints"]==completed["scores"][defender]["nativePoints"]
            assert summary["hybridPoints"]==completed["scores"][defender]["hybridPoints"]
            scores[defender]=dict(summary)
            for record in (min(choices,key=lambda x:(x[0],x[1]["index"])),max(choices,key=lambda x:(x[0],-x[1]["index"]))):
                examples.append(describe(plan,root,record[1],table))
        save(out/"positions.json",examples)
        stats=dict(branches=len(table),wholeOrigins=len(families),privateGuidedDecisions=checked,
                   verifiedPlies=sum(plies.values()),sources=plies,cleanExits=2*len(table),
                   connectedFamilySizes=list(map(len,components(families))), scores=scores,primarySha256=sha(root/"review.json"),
                   auditProtocolSha256=sha(protocol))
        save(out/"review.json",stats)
        print(json.dumps(stats))


if __name__=="__main__":
    main()
