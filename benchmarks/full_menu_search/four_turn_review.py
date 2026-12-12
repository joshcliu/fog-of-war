"""Audit how the committed history changes forecasts at identical frozen weights."""
from collections import defaultdict
import gzip
import json
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/"vendor/mit-starter")]
import chess
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from research.four_turn_private_policy import FourTurnPolicy, log_probabilities
from research.full_menu_player import Player
from research.private_action_returns import History


def main(path):
    plan = read(path)
    out = ROOT / plan["output"]
    review = read(out/"review.json")
    policy = FourTurnPolicy(out/"persistent.json")
    assert sha(out/"persistent.json") == review["results"]["persistent"]["sha256"]
    encoder = Player(ROOT/plan["prior"])
    with gzip.open(out/"persistent-private-predictions.jsonl.gz", "rt") as f:
        selected = {(r["game"],r["seat"],r["start"]):r for r in map(json.loads,f)}
    eligible = {(k[0],k[1]) for k in selected}
    folder = ROOT/plan["corpus"]
    event_file = folder/"private-trajectories.jsonl.gz"
    assert sha(event_file) == read(folder/"manifest.json")["trajectoriesSha256"]
    prefixes = read(folder/"private-prefixes.json")
    rows = []
    seen = set()
    with gzip.open(event_file,"rt") as f:
        for line in f:
            row=json.loads(line)
            game,side=row["game"],row["prefix"]
            if (game,side) not in eligible:
                continue
            assert row["split"]=="validation"
            h=History(side=="white")
            h.observe(prefixes[side]["observations"][0])
            block=None
            for ply,(uci,view) in enumerate(row["events"]):
                if uci is not None:
                    key=(game,side,ply)
                    if key in selected:
                        assert block is None
                        block=selected[key]
                        seen.add(key)
                        start=policy.start(encoder.states(h.view,h.memory[:64],True,ply)[0])
                        posterior=start.copy()
                        previous=[]
                    if block is not None:
                        legal=h.tracker.legal_moves()
                        names=[m.uci() for m in legal]
                        actual=names.index(uci)
                        terms=policy.experts(h.menu(legal,encoder))
                        frozen=np.logaddexp.reduce(start+terms,axis=1)
                        carried=np.logaddexp.reduce(posterior+terms,axis=1)
                        saved=block["steps"][len(previous)]
                        assert actual==saved["chosen"]
                        np.testing.assert_allclose(carried,saved["logp"],rtol=0,atol=8e-6)
                        rows.append(dict(game=game,side=side,ply=ply,group=row["group"],followup=bool(previous),
                                  prefix=list(previous),actual=uci,frozenTop=names[int(frozen.argmax())],
                                  carriedTop=names[int(carried.argmax())],gain=float(carried[actual]-frozen[actual]),
                                  frozenProbability=float(np.exp(frozen[actual])),carriedProbability=float(np.exp(carried[actual])),
                                  effectivePlans=float(np.exp(-np.exp(posterior)@posterior))))
                        previous.append(uci)
                        posterior=log_probabilities(posterior+terms[actual])
                        if len(previous)==len(block["steps"]):
                            block=None
                    h.tracker.record_move(chess.Move.from_uci(uci))
                h.observe(view)
            assert block is None
    assert seen==set(selected)
    follow=[r for r in rows if r["followup"]]
    assert all(abs(r["gain"])<1e-7 for r in rows if not r["followup"])
    blocks=defaultdict(list)
    for r in follow:
        blocks[r["group"]].append(r["gain"])
    gains=np.array([np.mean(v) for v in blocks.values()])
    rng=np.random.default_rng(156024574)
    ci=np.quantile(rng.choice(gains,(8000,len(gains))).mean(axis=1),[.025,.975])
    examples={}
    for label,kind in (("helped","carriedTop"),("hurt","frozenTop")):
        changes=[r for r in follow if r["ply"]>=24 and r["carriedTop"]!=r["frozenTop"] and r[kind]==r["actual"]]
        if changes:
            examples[label]=sorted(changes,key=lambda r:(r["gain"],r["game"],r["ply"]))[len(changes)//2]
    report=dict(diagnosticOnly=True,positions=len(rows),followups=len(follow),families=len(gains),
                sameWeightsNLLGain=float(gains.mean()),paired95=ci.tolist(),
                alteredFollowupTop=sum(r["frozenTop"]!=r["carriedTop"] for r in follow),
                medianEffectivePlans=float(np.median([r["effectivePlans"] for r in follow])),
                examples=examples,model=sha(out/"persistent.json"),source=sha(Path(__file__)))
    save(out/"prefix-memory-review.json",report)
    print(json.dumps(report),flush=True)


if __name__=="__main__":
    with compute_slot("replay frozen private plans and remove only the observed-action prefix"):
        main(Path(sys.argv[1]).resolve())
