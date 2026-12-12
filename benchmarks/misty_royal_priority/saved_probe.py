"""Retrospective policy intervention on all saved parent decisions, not outcomes."""
import argparse
from copy import deepcopy
import hashlib
import json
from pathlib import Path
import sys
from types import SimpleNamespace

ROOT=Path(__file__).resolve().parents[2];sys.path.insert(0,str(ROOT))
from benchmarks.misty_royal_priority.policy import select


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args()
    plan=json.loads(a.plan.read_text())
    import chess
    import fow_bounded as rt
    rt.ENABLE_KING_GUARD=True
    changes=[];total=eligible=0;hashes={}
    for relative in plan['savedMetricFiles']:
        path=ROOT/relative;data=path.read_bytes();hashes[relative]=hashlib.sha256(data).hexdigest()
        for row in map(json.loads,data.splitlines()):
            total+=1;g=row.get('kingGuard') or {}
            if row['source']=='emergency' or not g.get('completed'):continue
            eligible+=1
            legal=tuple(map(chess.Move.from_uci,g['counts']))
            original=chess.Move.from_uci(row['move'])
            result,note=select(original,legal,g,row['endpoint'],row['digest'])
            # Exercise the actual frozen final guard on the saved input as well.
            rt.CURRENT=SimpleNamespace(king_guard=deepcopy(g),legal_moves=legal,
                                       endpoint=row['endpoint'],digest=row['digest'])
            assert rt.finish_king_guard(chess.Move.from_uci(g['input'])).uci()==row['move']
            rt.CURRENT=None
            if note['changed']:
                assert g['counts'][result.uci()]==[g['worlds'],0]
                assert note['inputRisk'][1]*20>=g['worlds']
                changes.append(dict(source=relative,ply=row['ply'],**note))
    # Development regression is the observed failure; no claim of saving its game.
    row=json.loads((ROOT/plan['developmentMetricFile']).read_text().splitlines()[-1])
    g=row['kingGuard'];legal=tuple(map(chess.Move.from_uci,g['counts']))
    result,note=select(chess.Move.from_uci(row['move']),legal,g,row['endpoint'],row['digest'])
    assert row['move']=='g1f2' and result.uci()=='g1h2' and note['changed']
    assert total==plan['expectedSavedDecisions']
    print(json.dumps(dict(passed=True,total=total,eligible=eligible,changes=changes,
        development=note,inputHashes=hashes,strengthEvidence=False,
        limitation='Counterfactual final choices only; later histories are teacher-forced, not simulated outcomes.')))


if __name__=='__main__':main()
