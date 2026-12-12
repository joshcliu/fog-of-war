"""Verify native receipts, candidate choices, legal suffixes and clocks from the sealed archive."""
import argparse
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.belief_value.data import read,save,sha
from benchmarks.compute_slot import compute_slot
from benchmarks.emergency_handoff.continuation import prefix, HandoffPolicy
from benchmarks.emergency_handoff.study import compare
from research.selfplay.bot import load
from referee import fow_moves,observation,outcome,position_key


def audit(out,destination):
    import torch
    import json
    from collections import Counter
    torch.set_num_threads(1)
    plan=read(out/'protocol.json')
    assert plan==read(ROOT/'benchmarks/plans'/(plan['id']+'.json'))
    for path,h in {**plan['hashes'], **plan['remoteHashes']}.items():
        assert sha(ROOT/path)==h,path
    summaries=read(out/'results.json')
    assert len(summaries)==len(plan['branches'])
    model=load(ROOT/plan['model'])
    audited=0
    for s,c in zip(summaries,plan['branches']):
        assert s['spec']==c
        folder=out/f"branch-{c['index']:03d}"
        if s['status']=='failed':
            assert read(folder/'failure.json')['error']==s['error']
            continue
        assert sha(folder/'game.json')==s['sha256']
        g=read(folder/'game.json')
        assert g['spec']==c and g['status']==s['status'] and g['restore']==s['restore']
        assert read(folder/'partial.json')==g['moves']
        assert read(folder/'opponent/exit.json')['returncode']==0
        board,reps,clocks,own,theirs=prefix(ROOT/plan['corpus']/f"game-{c['parent']:04d}",c)
        ownside=board.turn
        messages=[json.loads(x) for x in (folder/'opponent/private-rpc.jsonl').read_text().splitlines()]
        requests=[m['value'] for m in messages if m['direction']=='input']
        replies=[m['value'] for m in messages if m['direction']=='output']
        assert len(requests)==len(replies) and requests[1]==dict(op='restore',seconds=120.,**theirs)
        assert replies[1]['worlds']==g['restore']['worlds'] and replies[1]['complete']
        if s['status']=='cold opponent empty':
            assert not replies[1]['worlds'] and not g['moves']
            continue
        player=HandoffPolicy(ownside,c['arm'],model,c['seed']+1)
        for n,view in enumerate(own['observations']):
            player.observe(view)
            if str(n) in own['ownMoves']:
                player.record(own['ownMoves'][str(n)])
        i=2
        for j,m in enumerate(g['moves']):
            assert outcome(board,reps) is None and len(board.move_stack)==m['ply']
            if j:
                player.observe(observation(board,ownside))
                assert requests[i]==dict(op='observe',observation=observation(board,not ownside))
                i+=1
            which=int(not board.turn)
            if board.turn==ownside:
                uci,legal=player.choose()
                assert uci==m['move'] and sorted(legal)==sorted(x.uci() for x in fow_moves(board))
                player.record(uci)
            else:
                assert requests[i]==dict(op='play',clock=clocks[which],increment=2.,iterations=None)
                assert replies[i]['move']==m['move'] and replies[i]['row']['source']==m['source']
                i+=1
            assert 0<=m['seconds']<clocks[which]
            clocks[which]+=2.-m['seconds']
            assert m['move'] in [x.uci() for x in fow_moves(board)]
            board.push_uci(m['move'])
            reps[position_key(board)]+=1
        assert requests[i:]==[dict(op='close')] and g['clocks']==clocks
        if s['status']=='complete':
            assert outcome(board,reps)==(s['result'],g['reason'])
            audited+=1
        else:
            assert s['status']=='censored' and len(g['moves'])==plan['maxSuffixPlies'] and outcome(board,reps) is None
    calculated=compare(plan,summaries)
    assert calculated==read(out/'comparison.json')
    save(destination,dict(verifiedComplete=audited,statuses=Counter(s['status'] for s in summaries),
                          comparison=calculated,planSha256=sha(out/'protocol.json')))


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('archive',type=Path)
    p.add_argument('receipt',type=Path)
    a=p.parse_args()
    with compute_slot('emergency-handoff-closed-review'):
        audit(a.archive,a.receipt)
