"""Verify the public prefixes, both private histories, clocks, full games and action returns."""
from collections import Counter, defaultdict
import gzip
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
import referee
from benchmarks.rc1_leader_forks.study import BRANCHES, SIDES, frames, role_for, shared, signature, summary
from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.v5_deadline_reserve.study import read, gz


def followup(source, new, side, boundary):
    # Branch and source share the player's complete private history and chosen
    # focal action. Check both ensuing observations before comparing decisions.
    ply = boundary + 2
    if len(source) <= ply+1 or len(new) <= ply+1:
        return 'terminal'
    if any(new[i][side] != source[i][side] for i in (ply-1,ply)):
        return 'differentViews'
    return 'sameMove' if new[ply+1]['move']==source[ply+1]['move'] else 'differentMove'


def evidence(out):
    p=read(out/'protocol.json')
    assert p==read(ROOT/'benchmarks/plans'/(p['id']+'.json'))
    assert shared.sha(ROOT/p['sourceAudit'])==p['sourceDigest']
    source_audit=read(ROOT/p['sourceAudit'])
    expected={c['game']:c for c in source_audit['cases'] if c['moves']['native']['move']!=c['moves']['expert']['move']}
    assert {c['game'] for c in p['cases']}==set(expected)
    for name,h in p['hashes'].items():assert shared.sha(ROOT/name)==h,name
    assert shared.sha(out/'prefix_player.py')==read(out/'parity.json')['supervisor']
    accepted=set(read(out/'admission.json')['eligible'])
    allocation=read(out/'allocation.json')['lanes']
    assert len(set(sum(allocation,[])))==len(allocation)*4
    warmups=[json.loads(s) for s in (out/'qualify.jsonl').read_text().splitlines()]
    assert len({r['id'] for r in warmups})==len(warmups)==2*len(expected)
    assert accepted=={game for game in expected if all(r['eligible'] for r in warmups if r['game']==game)}
    terminal=read(ROOT/'results/remote-jobs'/p['id']/'state.json')
    assert terminal['status'] in ('failed','completed')
    rows=[];outcomes=Counter();handoff=defaultdict(Counter);details=[];postplies=0
    incomplete=[];missing=[];branch_points={}
    for i,c in enumerate(p['cases']):
        g=read(ROOT/c['path']);original=g['frames'];old=frames(c);b=len(old)-1
        assert shared.sha(ROOT/c['path'])==c['sourceSha'] and original[:b+1]==old
        assert c['expert']==original[b+1]['move'] and c['afterClock']==original[b+1]['clocks']
        assert c['native']==expected[c['game']]['moves']['native']['move']
        if c['game'] not in accepted:continue
        details_row={k:c[k] for k in ('game','side','team','turn','expert','native')}
        for j,panel in enumerate(('v5','rc1')):
            key=c['game']+'-'+panel;pair=out/'play'/key
            if not pair.is_dir():
                missing.extend((key,branch) for branch in BRANCHES)
                continue
            done=(pair/'paired.json').exists()
            record=read(pair/('paired.json' if done else 'spec.json'))
            assert record['seed']==p['seedStart']+4*i+2*j
            canonical=read(out/'qualify'/key/'assessment.json')['prefix']
            assert read(pair/'worker/command.json')['cpuLane'] in allocation
            assert (read(pair/'worker/execution.json')['returncode']==0)==done
            for branch in BRANCHES:
                d=pair/branch
                if not d.exists():
                    assert not done
                    missing.append((key,branch));continue
                game=gz(d/'replay.json.gz');new=game['frames']
                receipt=read(d/'receipt.json')
                assert receipt['case']==c['game'] and receipt['branch']==branch and receipt['seed']==record['seed']
                assert receipt['roles']==[role_for(c,panel,s) for s in SIDES]
                if game['result']=='*':
                    assert not done and not (d/'score.json').exists()
                    assert game['reason']=='Infrastructure turn isolation failure' and not game.get('failedSide')
                    board=referee.FowBoard()
                    for ply,fr in enumerate(new):
                        if ply:
                            move=board.parse_uci(fr['move']);assert move in referee.fow_moves(board);board.push(move)
                        assert fr==referee.make_frame(board,fr['clocks'],fr['move'])
                        if ply<=b:assert fr==old[ply]
                    incomplete.append(dict(id=key,branch=branch,reason=game['reason'],lastRecordedPly=len(new)-1,
                                           forkPly=b,sha=shared.sha(d/'replay.json.gz')))
                    continue
                assert new[:b+1]==old and new[b+1]['move']==c[branch] and new[b+1]['clocks']==original[b+1]['clocks']
                audit_frames(game,10000)
                board=referee.FowBoard()
                for f in new[1:]:
                    mv=board.parse_uci(f['move']);assert mv in referee.fow_moves(board)
                    board.push(mv)
                for seat,side in enumerate(SIDES):
                    cmd=receipt['commands'][seat]
                    assert cmd[cmd.index('--brain')+1].endswith('/'+p['reserveBrain'])
                    assert cmd[cmd.index('--engine')+1].endswith('/'+p['stockfish'])
                    assert cmd[cmd.index('--role')+1]==role_for(c,panel,side)
                    assert cmd[cmd.index('--seed')+1]==str(record['seed']+seat)
                    with gzip.open(d/(side+'.jsonl.gz'),'rt') as f:trace=list(map(json.loads,f))
                    n=len(range(seat,b+1,2));actual=[f['move'] for f in new[seat+1::2]]
                    common=min(len(actual),len(trace))
                    assert [t['move'] for t in trace[:common]]==actual[:common]
                    assert len(actual)-1<=len(trace)<=len(actual)+int(game.get('failedSide')==side)
                    assert all(t['decisionSource']=='prefix' for t in trace[:n])
                    assert [signature(t) for t in trace[:n]]==canonical[side]
                score=read(d/'score.json');pts=.5 if game['result']=='1/2-1/2' else float((game['result']=='1-0')==(c['side']=='white'))
                assert (not done or score==record[branch]) and score['replay']==shared.sha(d/'replay.json.gz')
                branch_points[key,branch]=pts
                assert (pts,game['reason'],game.get('failedSide'))==(score['points'],score['reason'],score['failed'])
                outcomes[game['reason']]+=1;postplies+=len(new)-1-b
                if branch=='expert':
                    category=followup(original,new,c['side'],b)
                    handoff[panel][category]+=1
                    details_row[panel+'Followup']=category
            if done:
                details_row[panel]=[record['expert']['points'],record['native']['points']]
                rows.append(record)
        details.append(details_row)
    assert len(incomplete)+len(missing)+len(branch_points)==4*len(accepted)
    complete=not incomplete and not missing
    assert complete==(terminal['status']=='completed')
    stats=read(out/'summary.json') if complete else {}
    for panel,group in [('v5',[r for r in rows if r['panel']=='v5']),('rc1',[r for r in rows if r['panel']=='rc1']),('combined',rows)]:
        # Bootstrap samples depend on group ordering; reproduce the published
        # order only after independently deriving every game result.
        index={r['id']:r for r in group}
        recorded=[json.loads(s) for s in (out/'play.jsonl').read_text().splitlines()]
        ordered=[index[r['id']] for r in recorded if r.get('id') in index]
        assert len(ordered)==len(index)
        assert all(index[r['id']]=={k:v for k,v in r.items() if k!='ok'} for r in recorded if r.get('id') in index)
        partial=summary(ordered)
        if complete:assert partial==stats[panel]
        else:stats[panel]=partial
    bounds={}
    for panel in ('v5','rc1'):
        keys=[game+'-'+panel for game in accepted]
        def total(branch,unknown):
            return sum(branch_points.get((k,branch),unknown) for k in keys)
        bounds[panel]=[total('expert',0)-total('native',1),total('expert',1)-total('native',0)]
    return dict(summary=stats,eligible=len(accepted),censored=sorted(expected.keys()-accepted),
                endings=outcomes,pliesFromFork=postplies,followup=handoff,examples=details,
                complete=complete,unstarted=missing,unscored=incomplete,scoredBranches=len(branch_points),
                possibleFullPanelPointDifferences=bounds,plan=shared.sha(out/'protocol.json'),reviewer=shared.sha(Path(__file__)))

if __name__=='__main__':
    out=Path(sys.argv[1]);report=evidence(out)
    shared.save(out/'independent-review.json',report)
    print(json.dumps({k:v for k,v in report.items() if k!='examples'}))

