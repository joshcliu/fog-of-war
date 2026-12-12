"""Audit the eight original safety games and prove the revised checker rejects altered evidence."""
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.compute_slot import compute_slot
from benchmarks.search_value_checkpoint.study import metrics
from benchmarks.strategic_options.build import ARCHIVE
from benchmarks.strategic_options.register import write_new
from benchmarks.strategic_options.two_stage import checker,check_decision
from benchmarks.submission_composition.study import read,sha


def main():
    stem='sketch5-strategic-options-fast-2026-11-17-rc1'
    path=ROOT/'benchmarks/plans'/(stem+'.json')
    p=read(path);old=ROOT/p['output']
    assert read(old/'failure.json') and not list(old.glob('*/*population*/game'))
    assert read(old/'progress.json')['stages']['safety/option/frozen']==dict(games=8,points=5,failures=1)
    out=ROOT/'results/local-strategic-options-commit-audit-2026-11-17-v1'
    out.mkdir(exist_ok=False)
    check=checker(old/'option/package',ROOT/'results/local-strategic-options-fast-2026-11-17-v1/fast-options.so')
    roster=read(old/'roster.json')['bots']
    checked=[];changed=[]
    for g in p['games']:
        if g['stage']!='safety':continue
        folder=old/'option'/g['id']/'game'
        replay=read(folder/'replay.json')
        streams=[metrics(folder/(role+'.jsonl')) for role in ('candidate','opponent')]
        score=read(folder/'summary.json')
        report=check(replay,streams,score,[roster['candidate'],roster['frozen']],p['clocks']['safety'])
        changed.extend((r,g,replay,streams,score) for r in streams[0] if r['move']!=r['strategicOption']['native'])
        checked.append(dict(game=g['id'],score=score['score'],changed=report['verifiedOptions']))
    assert len(checked)==8 and len(changed)==2
    rejected=[]
    row,g,replay,streams,score=changed[0]
    view=replay['frames'][row['ply']][g['color']]
    for defect in ('wrongNative','unsafeFinal','staleGuard','wrongWire','wrongPrivateBranch'):
        try:
            if defect in ('wrongWire','wrongPrivateBranch'):
                bad=deepcopy(streams)
                altered=next(r for r in bad[0] if r['strategicOption']['reason']=='used followup')
                if defect=='wrongWire':altered['move']=altered['strategicOption']['native']
                else:altered['strategicOption']['mass']+=.1
                check(replay,bad,score,[roster['candidate'],roster['frozen']],p['clocks']['safety'])
            else:
                bad=deepcopy(row)
                if defect=='wrongNative':bad['strategicOption']['native']='a1a1'
                if defect=='staleGuard':bad['kingGuard']['endpoint']-=1
                if defect=='unsafeFinal':
                    bad['kingGuard']['counts'][bad['move']][1]=bad['kingGuard']['counts'][bad['strategicOption']['native']][1]+1
                check_decision(bad,view,g['color'])
        except AssertionError:
            rejected.append(defect)
        else:raise ValueError('accepted corrupt evidence: '+defect)
    report=dict(games=checked,faultsRejected=rejected,forfeits=0,originalAuditFailures=1,normalClockGames=0)
    write_new(out/'review.json',report)
    original=read(old/'qualification.json')
    p.update(id=stem+'-audit2',output='results/'+stem+'-audit2',qualifiedStudy=str(old.relative_to(ROOT)),
             runner='benchmarks/strategic_options/verified_games.py',registeredAt=datetime.now(timezone.utc).isoformat(),
             expectedArchive=original['archive'],auditAmendment='The release guard governs the first-stage recommendation. Audit it unchanged, then compare the actual second-stage decision to its entire sealed private policy, current guard, measured budget, and the actual referee wire. Fresh safety and all normal seeds shifted by 10000; same prior-qualified Linux ZIP. Stop on a single unaudited game.')
    for f in [path,out/'review.json',*[Path(__file__).with_name(n) for n in
                                        ('verified_games.py','two_stage.py','verify_audit.py','match_review.py','replay.py')]]:
        p['hashes'][str(f.relative_to(ROOT))]=sha(f)
    for f in (old/ARCHIVE,old/'qualification.json',old/'fast-qualification.json'):
        p['remoteHashes'][str(f.relative_to(ROOT))]=sha(f)
    for game in p['games']:
        seed=game['seed'];game['seed']+=10000;game['id']=game['id'].replace(str(seed),str(game['seed']))
    seeds={g['seed'] for g in p['games']}
    for pl in (ROOT/'benchmarks/plans').glob('*.json'):
        if '844147' in pl.read_text():
            existing=read(pl)
            if isinstance(existing,dict):assert not any(isinstance(g,dict) and g.get('seed') in seeds for g in existing.get('games',[]))
    write_new(ROOT/'benchmarks/plans'/(p['id']+'.json'),p)
    print(len(checked),'safety games',len(changed),'changed moves;',rejected)


if __name__=='__main__':
    with compute_slot('verify both option commit stages before qualifying the fresh Linux cohort'):
        main()
