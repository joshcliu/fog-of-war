"""Test full-width shortlist generation separately from estimating continuation values."""
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from statistics import median
import sys
from time import monotonic

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/"vendor/mit-starter")]
from benchmarks.compute_slot import compute_slot
from benchmarks.strategic_options.anytime_history import representatives
from benchmarks.strategic_options.history_plans import HERE, root_weights, tracker, weighted_solver
from benchmarks.strategic_options.policy import Options,safe_menu
from benchmarks.strategic_options.reserve_panel import LOCAL, LIBRARY
from benchmarks.strategic_options.survey import model_paths
from benchmarks.submission_composition.study import read, save, sha


def shared_menu(engine,worlds,view,menu,end):
    values, policies = {}, {}
    for move in menu:
        item, reason=engine.evaluate(worlds,view,move,end)
        if item is None:return None,{},reason
        values[move]=item["value"]
        policies[move]=item["byView"]
    base=menu[0]
    chosen=max(values,key=values.get)
    if values[chosen]-values[base]<.03:chosen=base
    return chosen,policies,values


def evaluate(item):
    case, expected=item
    row=case["row"]; view=case["views"][-1]
    prior=tracker(case["side"]=="white")
    for v in case["views"]:prior.observe(v)
    weights=root_weights(prior,row["roots"])
    engine=Options(LIBRARY,*model_paths())
    full=weighted_solver(engine,weights)
    # The production planner builds its menu before querying the expensive branch solver.
    menu=[]
    def note_action(*args):
        menu.append(args[2])
        return engine_evaluate(*args)
    engine_evaluate=full.evaluate
    full.evaluate=note_action
    gold, original=full.decide(row,view,monotonic()+10.)
    assert gold['move']==expected['move'] and menu==list(expected['values'])
    assert all(m in safe_menu(row) for m in menu)
    boards,mass=representatives(row["roots"],weights,case["side"]=="white")
    cheap=weighted_solver(engine,mass)
    small_probe,small_policies=cheap.decide(dict(row,roots=boards),view,monotonic()+10.)
    native=row["move"]
    started=monotonic()
    chosen, shared, values=shared_menu(cheap,boards,view,menu,started+10.)
    assert chosen is not None and chosen in safe_menu(row),values
    elapsed=monotonic()-started
    ref=gold["move"]
    def overlap(tables):
        if ref not in tables:return None
        overlap=sum(w for k,(_,w) in original[ref].items() if k in tables[ref])
        different=sum(w for k,(m,w) in original[ref].items() if k in tables[ref] and tables[ref][k][0]!=m)
        return dict(overlap=overlap,different=different)
    if small_probe["move"]==ref:reason="matched"
    elif small_probe["reason"] not in ("changed","ordinary preferred"):reason=small_probe["reason"]
    elif ref not in small_probe["values"]:reason="target absent from small menu"
    else:reason="target scored but not chosen"
    return dict(game=case["game"],ply=row["ply"],native=native,reference=ref,menu=menu,original=small_probe["move"],
                shared=chosen,originalReason=reason,small=small_probe,values=values,fullValues=gold["values"],
                originalOverlap=overlap(small_policies),sharedOverlap=overlap(shared),sharedSeconds=elapsed)


def main():
    file=HERE/"common-menu-design.json"
    p=read(file);out=ROOT/"results"/p["id"];out.mkdir(exist_ok=False)
    save(out/"protocol.json",p)
    inputs=[LOCAL/"private.json",LOCAL/"reference.json"]
    with ProcessPoolExecutor(max_workers=6) as pool:
        rows=list(pool.map(evaluate,zip(read(inputs[0]),read(inputs[1]),strict=True)))
    save(out/"cases.json",rows)
    changed=[r for r in rows if r["native"]!=r["reference"]]
    correct=lambda rs,label:sum(r[label]==r["reference"] for r in rs)
    stats={k:dict(correct=correct(rows,k),onChanges=correct(changed,k)) for k in ("original","shared")}
    summary=dict(positions=len(rows),referenceChanges=len(changed),arms=stats,
                 reasons=dict(Counter(r["originalReason"] for r in changed)),
                 medianSharedSeconds=median(r["sharedSeconds"] for r in rows))
    summary["passed"]=(stats["shared"]["correct"]>=max(.90*len(rows),stats["original"]["correct"]+4)
                       and stats["shared"]["onChanges"]>=.75*len(changed))
    save(out/"review.json",summary)
    save(out/"pins.json",{str(f.relative_to(ROOT)):sha(f) for f in [file,Path(__file__),LIBRARY,*inputs,*model_paths()]})
    print(summary)


if __name__=="__main__":
    with compute_slot("separate small-sample candidate selection from value estimation"):
        main()
