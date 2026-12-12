"""Audit both sides and summarize when the early policy actually decided a game move."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
from statistics import median
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
from benchmarks.compiled_reach import early_solve_matches as engine
from benchmarks.compiled_reach.native_policy_matches import summarize
from benchmarks.compute_slot import compute_slot
from benchmarks.leaf_learning.closed_review import final_decision
from referee import FowBoard, fow_moves, observation
from benchmarks.live_belief import study as live
from benchmarks.misty_goal_roster.match import replay_truth
from benchmarks.submission_composition.study import read, sha


def finish(planfile):
    plan = read(planfile)
    folder = ROOT / plan['output']
    assert read(folder/'protocol.json') == plan
    assert sha(folder/engine.ARCHIVE) == plan['remoteHashes'][plan['candidateArchive']]
    assert (folder/'failure.json').exists() or (folder/'review.json').exists()
    roster = read(folder/'roster.json')['bots']
    attempts = [json.loads(line) for line in (folder/'attempts.jsonl').read_text().splitlines()]
    assert len({a['index'] for a in attempts}) == len(attempts)
    scores, counts, times = defaultdict(Counter), defaultdict(Counter), defaultdict(list)
    endings, raw_errors, failures, games, pins = [], [], [], [], {}
    for a in attempts:
        spec = plan['games'][a['index']]
        stage, op, side = spec['stage'], spec['opponent'], spec['color']
        gdir = folder/'memory'/spec['id']/'game'
        if not a['ok']:
            failures.append(spec['id'])
        if a['game'] is None:
            continue
        game = read(gdir/'summary.json')
        assert game == a['game'] and all(game[k] == v for k,v in spec.items())
        replay = read(gdir/'replay.json')
        replay_truth(replay,plan['clocks'][stage])
        assert game['result'] == replay['result'] and game['reason'] == replay['reason']
        key = stage+'/'+op
        scores[key].update(games=1,points=game['score'],forfeits=int(bool(game['failure'] or replay.get('failedSide'))))
        scores[key][{1:'wins',.5:'draws',0:'losses'}[game['score']]] += 1
        scores[key][side] += game['score']
        streams = []
        for role,arm in [('candidate','memory'),('opponent','release' if op=='frozen' else 'parent')]:
            label = plan['labels'][arm]
            assert read(gdir/(role+'.launch.json'))['candidate'] == label
            rows=[json.loads(line) for line in (gdir/(role+'.jsonl')).read_text().splitlines()]
            streams.append(rows)
            if a['ok']:
                stats = engine.activation(rows,arm)
                if role=='candidate':
                    assert stats==read(gdir/'activation.json')
            actor = key+'/'+role
            for r in rows:
                c = counts[actor]
                c.update(decisions=1,emergencies=r['source']=='emergency',empty=r['currentWorlds']==0,
                         nonemptyEmergency=r['source']=='emergency' and r['currentWorlds']>0,
                         rssFreezes=bool((r.get('memoryGrowth') or {}).get('growthFrozen')),
                         uciRestarts=r['uci']['restarts'],uciKills=r['uci']['hardKills'])
                info = r.get('earlySolve') or {}
                for k in ('attempted','ready','used'):
                    c[k] += bool(info.get(k))
                if info.get('attempted'):
                    times[actor+'/earlySeconds'].append(info['seconds'])
                if r['iterations']:
                    times[actor+'/passes'].append(r['iterations'])
                    times[actor+'/treeNodes'].append(r['treeNodes'])
                if r['error']:
                    raw_errors.append(dict(id=spec['id'],role=role,ply=r['ply'],error=r['error'],source=r['source']))
        # Reconstruct the private root menu for every early decision that reached the wire.
        frame_board = FowBoard()
        candidate_by_ply = {r['ply']:r for r in streams[0]}
        for i, frame in enumerate(replay['frames'][1:]):
            row = candidate_by_ply.get(i)
            if row and row['earlySolve']['used']:
                view = replay['frames'][i][side]
                menu = set(fow_moves(frame_board))
                for fen in row['roots']:
                    world = FowBoard(fen)
                    assert world.turn == frame_board.turn and observation(world, world.turn) == view
                    assert set(fow_moves(world)) == menu
            frame_board.push_uci(frame['move'])
        if a['ok']:
            with patch.object(live,'strict_audit',engine.audit),patch.object(live,'verify_retained',engine.verify_retained):
                report = live.audited_result(replay,streams,game,[roster['candidate'],roster[op]],plan['clocks'][stage])
            on_host = read(gdir/'audit.json')
            assert on_host['passed']
            for key in ('startup','sides','retainedDeadlineEvents'):
                assert report[key] == on_host[key], (spec['id'],key)
        if game['reason']=='King capturable':
            lost = int(game['score']==1)
            lost_side=side if not lost else 'black' if side=='white' else 'white'
            r=streams[lost][-1]
            detail=final_decision(dict(spec,color=lost_side),replay['frames'],r)
            detail.update(loser='opponent' if lost else 'candidate',earlyUsed=(r.get('earlySolve') or {}).get('used'),opponent=op,stage=stage)
            endings.append(detail)
        for name in ('replay.json','candidate.jsonl','opponent.jsonl','summary.json'):
            pins[str((gdir/name).relative_to(ROOT))] = sha(gdir/name)
        games.append(game)
    official = read(folder/'review.json') if (folder/'review.json').exists() else None
    if official:
        assert len(games)==len(plan['games']) and not failures
        assert official['cells']==summarize(games)['cells']
    return dict(official=official,attempted=len(attempts),scores=scores,counts=counts,
                median={k:median(v) for k,v in times.items()},failed=failures,errors=raw_errors,terminal= endings,inputs=pins)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('plan',type=Path)
    parser.add_argument('output',type=Path)
    args=parser.parse_args()
    with compute_slot('closed early solve game audit'):
        report=finish(args.plan)
        with args.output.open('x') as f:
            json.dump(report,f,indent=2,allow_nan=False)
            f.write('\n')
        print(report['scores'],report['failed'])
