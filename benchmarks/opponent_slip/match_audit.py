"""Audit all candidate match telemetry, including which solve actually changed."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import sys

import numpy as np
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.checkpoint_rollouts.escape_support import exposed
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read, save, sha
from referee import FowBoard, fow_moves, observation
import chess

STUDY="sketch5-opponent-slip-games-2026-11-14-rc1"


def audit():
    base=ROOT/'results'/STUDY
    plan=read(base/'protocol.json')
    assert plan==read(ROOT/'benchmarks/plans'/(STUDY+'.json'))
    assert sha(ROOT/plan['archive'])==plan['archiveSha256']
    assert read(base/'inputs-before.json')==read(base/'inputs-after.json')
    assert read(base/'gate.json')['completed']
    assert read(base/'startup-audit.json')['initializations']==2*len(plan['games'])
    groups=defaultdict(Counter)
    paired=defaultdict(lambda:defaultdict(list))
    records=[]
    for spec in plan['games']:
        folder=base/spec['id']/'game'
        summary=read(folder/'summary.json')
        rep=read(folder/'replay.json')
        assert not summary['failure'] and read(folder/'audit.json')['passed']
        assert read(folder/'candidate.launch.json')['candidate']=='Fogitos Opponent Slip Search RC1'
        frames=rep['frames']
        rows={r['ply']:r for r in map(json.loads,(folder/'candidate.jsonl').read_text().splitlines())}
        side=spec['color']=='white'
        board=FowBoard()
        note={}
        switched=changed=0
        for f,nxt in zip(frames,frames[1:]):
            if side==board.turn:
                r=rows[f['ply']]
                assert observation(board,side)==f[spec['color']]
                assert r['move']==nxt['move'] and r['error'] is None
                receipt=r['opponentSlip']
                n=receipt['changedSetVisits']
                assert type(n) is int and n>=0 and receipt['uniformProbability']==.125
                switched+=n>0
                changed+=n
                if nxt['ply']==frames[-1]['ply'] and summary['score']==0:
                    safe=sorted(m.uci() for m in fow_moves(board) if not exposed(board,m.uci()))
                    guard=r.get('kingGuard') or {}
                    note=dict(ply=r['ply'],move=r['move'],worlds=r['currentWorlds'],source=r['source'],
                              guardCount=(guard.get('counts') or {}).get(r['move']),safeExamples=safe[:4],
                              inputClock=r['inputClockSeconds'],nonuniformSetVisits=n)
                    next_board=board.copy(stack=False)
                    next_board.push_uci(r['move'])
                    king=next_board.king(side)
                    note['attackers']=[dict(square=chess.square_name(sq),piece=next_board.piece_at(sq).symbol(),
                                  private=f[spec['color']][sq]) for sq in next_board.attackers(not side,king)] if king is not None else []
            board.push_uci(nxt['move'])
        assert len(rows)==sum(i%2==(0 if side else 1) for i in range(len(frames)-1))
        group=groups[spec['stage']+'/'+spec['opponent']]
        group.update(games=1,points=summary['score'],decisions=len(rows),affectedTurns=switched,
                     affectedGames=int(switched>0),strategicSetVisits=changed,
                     emergencies=sum(r['source']=='emergency' for r in rows.values()),
                     threatSeenFinals=int(bool(note.get('guardCount') and note['guardCount'][1])))
        group[spec['color']+'Points']+=summary['score']
        if spec['stage']=='population':
            paired[spec['opponent']][spec['seed']].append(summary['score'])
        records.append(dict(game=spec['id'],score=summary['score'],trace=sha(folder/'candidate.jsonl'),
                            replay=sha(folder/'replay.json'),affected=switched,terminalLoss=note or None))
    intervals={}
    for op,seeds in paired.items():
        assert len(seeds)==12 and all(len(pair)==2 for pair in seeds.values())
        x=[sum(pair)/2 for pair in seeds.values()]
        sample=np.random.default_rng(115300001).choice(x,(10000,len(x))).mean(axis=1)
        intervals[op]=np.quantile(sample,[.025,.975]).tolist()
    passed=all(g['points']>=15 and g['affectedTurns']>0 for k,g in groups.items() if k.startswith('population/'))
    result=dict(groups=groups,pairedIntervals=intervals,strengthScreenPassed=passed,forfeits=0,
                archive=plan['archiveSha256'], records=records)
    save(ROOT/'results/opponent-slip-match-review-rc1.json',result)
    print(json.dumps({k:v for k,v in result.items() if k!='records'},indent=2))


if __name__=='__main__':
    with compute_slot('review all opponent-slip strength games'):
        audit()
