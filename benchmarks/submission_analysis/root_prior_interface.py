"""Passive model-interface audit of every saved release root, no fitted model."""
import argparse
from collections import Counter
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import signal
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import numpy as np
import referee
from benchmarks.compute_slot import compute_slot
from benchmarks.inventory_learning.data import export_private, facts_from_private
from benchmarks.joint_belief.inventory_review import possible
from research.belief_runtime import InventoryMasks
from research.selfplay.inventory_feasibility import analyze_placement


def read(path):return json.loads(path.read_text())
def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def placement(board, side):
    result=np.zeros(64,dtype=np.int64)
    for square,piece in board.piece_map().items():
        if piece.color!=side:result[square if side else square^56]=piece.piece_type
    return result


def analyze_roots(row,view,feature,fact):
    # Inputs are saved belief roots and the actor's private endpoint only.
    boards=[referee.FowBoard(fen) for fen in row['roots']]
    assert all(b.turn==fact.side and referee.observation(b,fact.side)==view for b in boards)
    if not boards:return dict(ply=row['ply'],roots=0,validRoots=0,duplicatePlacements=0,duplicateFens=0,placementUniformTv=0.),set()
    tokens=np.stack([placement(b,fact.side) for b in boards])
    masks=InventoryMasks(feature,fact)
    failures=[]
    # Invalid saved beliefs are a diagnostic outcome, not an excuse to remove roots.
    try:masks.masks(tokens)
    except ValueError:
        for i,token in enumerate(tokens):
            try:masks.masks(token[None])
            except ValueError as error:failures.append(dict(index=i,error=str(error)))
    reasons=[]
    for i,token in enumerate(tokens):
        a=analyze_placement(token,fact)
        b=possible(token,fact.captures,'white' if fact.side else 'black',fact.ply)
        assert b==(not a['reasons'])
        if a['reasons']:reasons.append(dict(index=i,reasons=a['reasons']))
    # A scorer refusal for constraints stricter than this inventory audit is retained separately.
    encodings=[x.astype(np.uint8).tobytes() for x in tokens]
    counts=Counter(encodings);n=len(tokens);k=len(counts)
    weights=[1/k/counts[x] for x in encodings]
    tv=.5*sum(abs(v-1/n) for v in weights)
    assert abs(sum(weights)-1)<1e-12
    bad={x['index'] for x in failures}|{x['index'] for x in reasons}
    return dict(ply=row['ply'],roots=n,validRoots=n-len(bad),distinctPlacements=k,
        duplicatePlacements=n-k,duplicateFens=n-len(set(row['roots'])),
        duplicateStateFields=n-len({' '.join(f.split()[:4]) for f in row['roots']}),
        placementMultiplicities=sorted(counts.values(),reverse=True),placementUniformTv=tv,
        maskRefusals=failures,inventoryRefusals=reasons),set(encodings)


def inspect(folder):
    assert read(folder/'audit.json')['passed']
    replay=read(folder/'replay.json');summary=read(folder/'summary.json');side=summary['color'];ours=side=='white'
    rows=[json.loads(line) for line in (folder/'candidate.jsonl').read_text().splitlines()]
    private=export_private(replay,side)
    redacted=deepcopy(replay)
    for key in ('result','reason','id','whitePlayerId','blackPlayerId'):redacted[key]='hidden'
    for ply,frame in enumerate(redacted['frames']):
        frame['board']=frame['black' if ours else 'white']='hidden'
        if ply and (((ply-1)%2==0)!=ours):frame['move']='hidden'
        frame['clocks']=[-1,-1]
    checked=export_private(redacted,side)
    assert all(np.array_equal(private[k],checked[k]) for k in private)
    facts=facts_from_private(private,side)
    assert [r['ply'] for r in rows]==private['decisions'].tolist()
    records=[];sets={}
    for row,fact in zip(rows,facts):
        ply=row['ply'];assert row['move']==replay['frames'][ply+1]['move']
        result,placements=analyze_roots(row,redacted['frames'][ply][side],private['features'][ply],fact)
        records.append(result);sets[ply]=placements
    # Referee state enters only after all root/private interface results are fixed.
    board=referee.FowBoard();lookup={r['ply']:(r,f) for r,f in zip(records,facts)}
    for frame in replay['frames']:
        ply=frame['ply']
        if ply:board.push_uci(frame['move'])
        assert frame['white']==referee.observation(board,True) and frame['black']==referee.observation(board,False)
        if ply not in lookup:continue
        record,fact=lookup[ply];actual=placement(board,ours)
        assert not analyze_placement(actual,fact)['reasons']
        assert possible(actual,fact.captures,side,ply)
        InventoryMasks(private['features'][ply],fact).masks(actual[None])
        record['actualPlacementInRootsPosthoc']=actual.astype(np.uint8).tobytes() in sets[ply]
    return dict(id=summary['id'],score=summary['score'],opponent=summary['opponent'],decisions=records,
                privateRedactionPassed=True,allActualPlacementsAdmitted=True)


def main():
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);a=p.parse_args();plan=read(a.plan)
    out=ROOT/plan['output'];out.mkdir(exist_ok=False);start=time.monotonic()
    def timeout(*_):raise TimeoutError('Passive interface audit wall limit')
    signal.signal(signal.SIGALRM,timeout);signal.alarm(plan['wallSeconds'])
    try:
        with compute_slot(plan['id']):
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            (out/'protocol.json').write_text(json.dumps(plan,indent=2)+'\n')
            games=[inspect(ROOT/name) for name in plan['gameFolders']];assert len(games)==72
            totals={}
            for label,predicate in [('all',lambda g:True),('wins',lambda g:g['score']==1),('draws',lambda g:g['score']==.5),('losses',lambda g:g['score']==0)]:
                group=[g for g in games if predicate(g)];rows=[r for g in group for r in g['decisions']];nonempty=[r for r in rows if r['roots']]
                totals[label]=dict(games=len(group),decisions=len(rows),emptyRootDecisions=len(rows)-len(nonempty),
                    rootEntries=sum(r['roots'] for r in rows),validRootEntries=sum(r['validRoots'] for r in rows),
                    decisionsWithRefusedRoots=sum(r['validRoots']!=r['roots'] for r in rows),
                    duplicatePlacementDecisions=sum(r['duplicatePlacements']>0 for r in rows),
                    duplicateFenDecisions=sum(r['duplicateFens']>0 for r in rows),
                    duplicateStateFieldDecisions=sum(r.get('duplicateStateFields',0)>0 for r in rows),
                    distinctPlacementRootEntries=sum(r.get('distinctPlacements',0) for r in rows),
                    placementUniformTvMaximum=max(r['placementUniformTv'] for r in rows),
                    placementUniformTvMeanNonempty=float(np.mean([r['placementUniformTv'] for r in nonempty])),
                    actualPlacementPresentPosthoc=sum(r['actualPlacementInRootsPosthoc'] for r in nonempty))
            for name,digest in plan['hashes'].items():assert sha(ROOT/name)==digest,name
            result=dict(passed=True,checkedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-start,
                summary=totals,games=games,sourcePins=len(plan['hashes']),privateRedactionPassed=True,
                truthOnlyPosthoc=True,allActualPlacementsAdmitted=True,modelUsed=False,newPolicy=False,
                descriptiveOnly=True,fullHistoryCertification=False,strengthEvidence=False,defaultChanged=False)
            (out/'review.json').write_text(json.dumps(result,indent=2,allow_nan=False)+'\n');print(json.dumps(totals,indent=2))
    except BaseException as error:
        (out/'failure.json').write_text(json.dumps(dict(error=repr(error)),indent=2)+'\n');raise
    finally:signal.alarm(0)


if __name__=='__main__':main()
