"""Rebuild eligibility from the upstream replays and score both second-action branches."""
from collections import Counter
from pathlib import Path
import gzip
import json
import sys

ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import referee
from benchmarks.obscuro_transfer.study import audit_frames
from benchmarks.rc1_leader_forks.study import frames, shared, signature, summary, role_for
from benchmarks.v5_deadline_reserve.study import read,gz


def audit(directory):
    p=read(directory/'protocol.json')
    assert p==read(ROOT/'benchmarks/plans'/(p['id']+'.json'))
    for f,h in p['hashes'].items():assert shared.sha(ROOT/f)==h,f
    parent=read(ROOT/p['parentPlan'])
    lookup={c['game']:c for c in parent['cases']}
    chosen=read(directory/'selection.json')
    specs={s['id']:s for s in chosen['cases']}
    reasons={};localframes={};public={}
    prior=ROOT/parent['output']
    for i,c in enumerate(parent['cases']):
        if c['game'] not in read(prior/'admission.json')['eligible']:continue
        source=ROOT/c['path'];assert shared.sha(source)==c['sourceSha']
        recorded=read(source)['frames'];b=len(c['history']);side=c['side']
        for j,panel in enumerate(('v5','rc1')):
            key=c['game']+'-'+panel
            replay=gz(prior/'play'/key/'expert'/'replay.json.gz')['frames']
            assert replay[:b+1]==recorded[:b+1] and replay[b+1]['move']==recorded[b+1]['move']
            if len(recorded)<=b+3 or len(replay)<=b+3:reason='terminal'
            elif any(recorded[i][side]!=replay[i][side] for i in (b+1,b+2)):reason='differentViews'
            elif recorded[b+3]['move']==replay[b+3]['move']:reason='sameMove'
            else:reason='eligible'
            reasons[key]=reason
            if reason=='eligible':
                s=specs[key];new=s['case']
                assert new['native']==replay[b+3]['move'] and new['expert']==recorded[b+3]['move']
                assert s['seed']==p['seedStart']+4*i+2*j
                assert frames(new)==replay[:b+3] and new['afterClock']==replay[b+3]['clocks']
                localframes[key]=replay[:b+3];public[key]=recorded[b+3]['move']
    assert reasons==chosen['categories'] and dict(Counter(reasons.values()))==chosen['counts']
    assert set(specs)==set(localframes)
    receipt=dict(counts=chosen['counts'],registered=len(lookup),families=len({s['game'] for s in specs.values()}),
                 secondActions=len(specs),source=shared.sha(directory/'protocol.json'))
    if (directory/'closure.json').is_file():
        receipt['closure']=read(directory/'closure.json')
        return receipt
    a=read(directory/'admission.json')
    assert sorted(set(a['eligible'])|set(a['excluded']))==sorted(specs)
    pairs=[];postplies=0;examples=[];endings=Counter()
    for key in a['eligible']:
        s=specs[key];where=directory/'play'/key;c=s['case'];n=len(c['history'])
        er=read(where/'worker/execution.json');assert er['returncode']==0
        base=read(directory/'qualify'/key/'assessment.json')['prefix']
        assert read(where/'spec.json')==s
        row=read(where/'paired.json')
        record={'id':key,'game':s['game'],'panel':s['panel']}
        for branch in ('native','expert'):
            d=where/branch;score=read(d/'score.json');g=gz(d/'replay.json.gz')
            assert score==row[branch] and score['replay']==shared.sha(d/'replay.json.gz')
            audit_frames(g,10000)
            fs=g['frames'];assert fs[:n+1]==localframes[key] and fs[n+1]['clocks']==c['afterClock']
            assert fs[n+1]['move']==c[branch]
            assert branch!='expert' or fs[n+1]['move']==public[key]
            board=referee.FowBoard()
            for f in fs[1:]:
                m=board.parse_uci(f['move']);assert m in referee.fow_moves(board)
                board.push(m)
            receipt_cmd=read(d/'receipt.json')
            for i,side in enumerate(('white','black')):
                cmd=receipt_cmd['commands'][i]
                assert cmd[cmd.index('--brain')+1].endswith('/'+p['reserveBrain'])
                assert cmd[cmd.index('--seed')+1]==str(s['seed']+i)
                assert cmd[cmd.index('--role')+1]==role_for(c,s['panel'],side)
                with gzip.open(d/(side+'.jsonl.gz'),'rt') as f:t=list(map(json.loads,f))
                length=len(base[side]);assert [signature(r) for r in t[:length]]==base[side]
                assert all(r['decisionSource']=='prefix' for r in t[:length])
                actions=[f['move'] for f in fs[i+1::2]];common=min(len(actions),len(t))
                assert len(actions)-1<=len(t)<=len(actions)+int(g.get('failedSide')==side)
                assert actions[:common]==[r['move'] for r in t[:common]]
            pts=.5 if g['result']=='1/2-1/2' else float((g['result']=='1-0')==(c['side']=='white'))
            assert (pts,g['reason'],g.get('failedSide'))==(score['points'],score['reason'],score['failed'])
            record[branch]=score;postplies+=len(fs)-1-n;endings[g['reason']]+=1
        assert record==row;pairs.append(record)
        examples.append(dict(game=s['game'],panel=s['panel'],side=c['side'],turn=c['turn'],
                             moves=[c[k] for k in ('expert','native')],points=[row[k]['points'] for k in ('expert','native')]))
    ref=read(directory/'summary.json');actual={}
    order=[json.loads(s)['id'] for s in (directory/'play.jsonl').read_text().splitlines()]
    assert len(order)==len(set(order))==len(pairs)
    data=sorted(pairs,key=lambda r:order.index(r['id']))
    for panel in ('v5','rc1','combined'):
        group=[r for r in data if panel=='combined' or r['panel']==panel];actual[panel]=summary(group)
        assert actual[panel]==ref[panel]
    receipt.update(summary=ref,examples=examples,postplies=postplies,endings=endings)
    return receipt

def closed_parent_coverage(path):
    p=read(path);parent=read(ROOT/p['parentPlan']);out=ROOT/parent['output']
    verified=read(out/'independent-review.json');assert not verified['complete']
    cases={s['game']:s for s in parent['cases']}
    eligibility={};counts=Counter();by_panel=Counter();possible=set();confirmed=set()
    for gid,c in cases.items():
        b=len(c['history']);s=c['side'];source=ROOT/c['path'];assert shared.sha(source)==c['sourceSha']
        old=read(source)['frames']
        for panel in ('v5','rc1'):
            key=gid+'-'+panel;f=out/'play'/key/'expert'/'replay.json.gz'
            if not f.is_file():
                assert [key,'expert'] in verified['unstarted']
                possible.add(gid);category='missing'
            else:
                new=gz(f)['frames'];assert new[:b+1]==old[:b+1] and new[b+1]['move']==old[b+1]['move']
                demo=p['demonstrations'][gid]
                if len(old)<=b+3 or len(new)<=b+3:category='terminal'
                else:
                    assert demo==dict(views=[old[k][s] for k in (b+1,b+2)],followup=old[b+3]['move'])
                    if [new[k][s] for k in (b+1,b+2)]!=demo['views']:category='differentViews'
                    elif new[b+3]['move']==demo['followup']:category='sameMove'
                    else:
                        assert old[b+3]['move']!=new[b+3]['move']
                        category='eligible';confirmed.add(gid);by_panel[panel]+=1
            counts[category]+=1;eligibility[key]=category
    assert counts['eligible']==sum(by_panel.values()) and len(confirmed)<p['minOpenings']
    return dict(state='closed_before_games',parentComplete=verified['complete'],knownEligibleOpenings=len(confirmed),
            minimumOpenings=p['minOpenings'],upperBoundOpenings=len(confirmed|possible),eligibleByDefender=by_panel,
            counts=counts,allCases=eligibility,source=shared.sha(out/'independent-review.json'),protocol=shared.sha(path))

if __name__=='__main__' and sys.argv[1]=='--closed-parent':
    report=closed_parent_coverage(Path(sys.argv[2]))
    shared.save(ROOT/'results/local-rc1-leader-followup-enrollment-2026-11-19.json',report)
    print(json.dumps({k:v for k,v in report.items() if k!='allCases'}))
elif __name__=='__main__':
    out=Path(sys.argv[1]);report=audit(out);shared.save(out/'independent-review.json',report)
    print(json.dumps({k:v for k,v in report.items() if k!='examples'}))

