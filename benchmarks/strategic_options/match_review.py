"""Reconstruct actual private branches and audit head-to-head and population scores."""
from collections import Counter,defaultdict
from pathlib import Path
import sys
from time import monotonic

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from referee import FowBoard,observation,position_key
from benchmarks.compute_slot import compute_slot
from benchmarks.continual_search.startup_admission import audit as inspect_starts
from benchmarks.live_belief.study import audited_result
from benchmarks.search_value_checkpoint.review import interval
from benchmarks.search_value_checkpoint.study import metrics
from benchmarks.strategic_options.build import ARCHIVE
from benchmarks.strategic_options.games import activation,summarize
from benchmarks.strategic_options.policy import Options,safe_menu
from benchmarks.strategic_options.register import write_new
from benchmarks.strategic_options.replay import impacts
from benchmarks.submission_composition.study import read,sha


def replay_options(engine,spec,frames,rows,summary):
    pending=None
    board=FowBoard()
    reps=Counter([position_key(board)])
    seat=spec['color']
    log={r['ply']:r for r in rows}
    events=[]
    for ply,f in enumerate(frames[:-1]):
        played=frames[ply+1]['move']
        if ply in log:
            row=log.pop(ply)
            info=row['strategicOption']
            assert played==row['move'] and f[seat]==observation(board,seat=='white')
            raw=dict(row,move=info['native'])
            reason=info['reason']
            if pending is not None:
                origin,first,policy=pending
                assert ply==origin+2 and f['ply']==ply and frames[ply-1]['move']==first
                branch=policy.get(frames[ply-1][seat]+'|'+f[seat])
                expected='unseen observation' if branch is None else ('used followup' if branch[0] in safe_menu(raw) else 'guard veto')
                assert expected==reason,(expected,reason,spec['id'],ply)
                if expected=='used followup':
                    assert branch[0]==played and abs(branch[1]-info['mass'])<1e-10
                pending=None
            if reason=='changed':
                fixed,tables=engine.decide(raw,f[seat],monotonic()+8.)
                assert fixed['move']==played and fixed['reason']==reason
                assert max(abs(fixed['values'][m]-v) for m,v in info['values'].items())<1e-9
                pending=ply,played,tables[played]
            if played!=info['native']:
                events.append(dict(game=spec['id'],opponent=spec['opponent'],seat=seat,ply=ply,
                                   reason=reason,score=summary['score'],privateView=f[seat],roots=len(row['roots']),
                                   currentWorlds=row['currentWorlds'],ordinary=impacts(board,info['native'],reps),
                                   actual=impacts(board,played,reps),kind=('attack' if played==info.get('attack') else
                                   'evacuation') if reason=='changed' else 'contingent followup',
                                   playedReply=frames[ply+2]['move'] if ply+2<len(frames) else None))
        board.push_uci(played)
        reps[position_key(board)]+=1
    assert not log
    return events


def main(path):
    p=read(path);out=ROOT/p['output']
    assert read(out/'protocol.json')==p
    parent=read(out/'review.json')
    q=read(out/'qualification.json')
    assert q['archive']==sha(out/ARCHIVE)==parent['archive'] and q['native']==sha(out/'option/package/options.so')
    assert q['wire']['off']==q['wire']['frozen']==q['wire']['enabled']
    assert read(out/'fast-qualification.json')['passed']
    pins=read(out/'pins.json')
    for k,v in {**p['hashes'],**p['remoteHashes']}.items():assert pins[k]==sha(ROOT/k)==v,k
    for k,v in pins.items():
        if (ROOT/k).is_file():assert sha(ROOT/k)==v,k
    engine=Options(ROOT/'results/local-strategic-options-fast-2026-11-17-v1/fast-options.so',
                   ROOT/p['odds'],ROOT/p['head'])
    roster=read(out/'roster.json')['bots']
    scores=defaultdict(dict);cells=defaultdict(Counter);events=[];summaries=[]
    for g in p['games']:
        arm,op,stage,side=[g[k] for k in ('arm','opponent','stage','color')]
        folder=out/arm/g['id']/'game'
        replay=read(folder/'replay.json');summary=read(folder/'summary.json');summaries.append(summary)
        assert read(folder/'spec.json')==g and all(summary[k]==v for k,v in g.items())
        assert read(folder/'candidate.launch.json')['candidate']==replay[side]==p['labels'][arm]
        groups=[metrics(folder/(role+'.jsonl')) for role in ('candidate','opponent')]
        audited_result(replay,groups,summary,[roster['candidate'],roster[op]],p['clocks'][stage])
        assert read(folder/'audit.json')['passed'] and summary['failure'] is None
        counts=activation(groups[0],arm)
        assert counts==read(folder/'activation.json')
        if op=='frozen':
            opposite='white' if side=='black' else 'black'
            assert replay[opposite]==read(folder/'opponent.launch.json')['candidate']==p['labels']['release']
            activation(groups[1],'release')
        if arm=='option':
            events.extend(replay_options(engine,g,replay['frames'],groups[0],summary))
        c=cells['/'.join((stage,arm,op))]
        c.update(counts);c.update(games=1,points=summary['score'],decisions=len(groups[0]),
                                  emergencies=sum(r['source']=='emergency' for r in groups[0]))
        c[{1:'wins',0:'losses',.5:'draws'}[summary['score']]]+=1
        if stage=='population':scores[arm,op][g['seed'],side]=summary['score']
    def pairs(a,b=None):
        assert b is None or a.keys()==b.keys()
        return interval({s:mean([(a[s,c]-(b[s,c] if b else 0)) for c in ('white','black')]) for s,c in a})
    from statistics import mean
    intervals={o:pairs(scores['option',o],scores['release',o]) for o in ('auxiliary','misty-opening')}
    intervals['vsFrozen']=pairs(scores['option','frozen'])
    options=summarize(p,summaries)
    for k,v in options.items():assert parent[k]==v
    starts=inspect_starts(sorted(out.glob('*/*/game/startup-admission.jsonl')),p['resources']['startupSlots'])
    assert starts['initializations']==2*len(summaries)
    write_new(out/'actual-options.json',events)
    write_new(out/'independent-review.json',dict(summary=options,cells=cells,paired=intervals,
              reconstructedChanges=len(events),checkedLaunches=starts['initializations'],failures=0))
    print(options['pointsOutOf24'], options['bothChangedGames'],options['qualified'])


if __name__=='__main__':
    with compute_slot('audit sealed games and reproduce actual contingent moves'):
        main(Path(sys.argv[1]))
