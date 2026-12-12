"""Gated monotonic-guard integration and frozen Fogitos v5 comparison."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
import os
from pathlib import Path
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]


def read(p):return json.loads(Path(p).read_text())
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def save(p,value):
    p.parent.mkdir(parents=True,exist_ok=True)
    with p.open('x') as f:json.dump(value,f,indent=2);f.write('\n')


def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True)
    a=ap.parse_args();plan=read(a.plan)
    from benchmarks.compute_slot import compute_slot
    from benchmarks.continual_search.resources import hardware
    from benchmarks.misty_issue_combination.parallel_remainder import schedule
    import benchmarks.guard_monotonic_games.run as parallel
    assert plan['status']=='registered';started=time.monotonic()
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(exist_ok=False);save(out/'protocol.json',plan)
        pins={**plan['hashes'],**plan['remoteHashes']}
        package_root=ROOT/plan['opponent']['root'];package=read(package_root/'package-manifest.json')
        assert sha(package_root/'package-manifest.json')==plan['opponent']['manifestSha256']
        for name,item in package['files'].items():
            path=package_root/name
            assert path.resolve().is_relative_to(package_root.resolve()) and path.stat().st_size==item['bytes']
            pins[str(path.relative_to(ROOT))]=item['sha256']
        python=ROOT/plan['python'];pins[str(python.resolve().relative_to(ROOT))]=sha(python.resolve())
        def verify():
            actual={p:sha(ROOT/p) for p in pins};assert actual==pins,'Source or binary changed';return actual
        save(out/'inputs-before.json',verify())
        prerequisite=read(ROOT/plan['qualificationReview'])
        assert prerequisite['passed'] and prerequisite['correctedAdverseRedirects']>0
        save(out/'frozen-manifest.json',dict(hashes=pins,protocolSha256=sha(a.plan),
            qualifiedNativeSha256=plan['qualifiedNativeSha256'],
            defaultChanged=False))
        hw=hardware(plan['resources'],plan['resources']['maximumWorkers']);save(out/'hardware.json',hw)
        parallel.LANES=hw['lanes'];os.sched_setaffinity(0,{c for lane in hw['lanes'] for c in lane})
        slots=out/'startup-slots';slots.mkdir(exist_ok=False)
        for i in range(plan['resources']['startupSlots']):(slots/str(i)).touch(exist_ok=False)
        attempts=[];summaries=[];failed=False
        def progress(status):
            parallel.save(out/'progress.json',dict(status=status,attempts=attempts,games=summaries,
                checkedAt=datetime.now(timezone.utc).isoformat(),partial=status!='completed',workers=len(hw['lanes'])))
        try:
            def qualify(label,index=None,arm='on',lane=0):
                folder=out/label
                command=[python,ROOT/'benchmarks/misty_thp/launch.py','--mode','off','--',python,'-I','-S','-B',
                    ROOT/'benchmarks/guard_monotonic_games/qualify_v2.py','--plan',a.plan.resolve(),
                    '--output',folder,'--arm',arm]
                if index is not None:command+=['--index',str(index)]
                ex=parallel.run_logged(command,folder,lane,timeout=300,slot_fd=fd)
                assert ex['returncode']==0,label+' failed'
                result=read(folder/'result.json');assert result['passed'];return result
            progress('integration contracts');qualify('contracts')
            def qualification(index,lane):
                data={arm:qualify(f'qualification-{index}-{arm}',index,arm,lane)for arm in ('parent','off','on')}
                assert all(r['diagnosticMaterialGuardsBypassed']for r in data.values())
                assert data['on']['installedPrune']=='<isolated-monotonic-material-prune>'
                assert data['parent']['installedPrune']==data['off']['installedPrune']=='<isolated-catastrophe-shortcircuit>'
                assert data['parent']['fixed']==data['off']['fixed'],'Default-off full-turn parity'
                assert data['parent']['fixed']['raw']==data['on']['fixed']['raw'],'Unexpected raw search change'
                return dict(index=index,lane=lane,ok=True)
            qualification_rows=schedule(list(range(len(plan['cases']))),hw['lanes'][:len(plan['cases'])],qualification,lambda row:None)
            assert len(qualification_rows)==len(plan['cases']) and all(r['ok']for r in qualification_rows)
            save(out/'qualification.json',dict(passed=True,cases=len(qualification_rows),rows=qualification_rows,
                rawSearchUnchanged=True,rawDefaultOffParity=True,diagnosticMaterialGuardsBypassed=True,strengthEvidence=False))
            for phase in ('safety','screen'):
                specs=list(range(len(plan[phase])))
                def run(index,lane):
                    assert time.monotonic()-started<plan['wallSeconds']-plan['maxGameSeconds'],'Study wall guard'
                    spec=plan[phase][index];folder=out/spec['id']
                    command=[python,ROOT/'benchmarks/guard_monotonic_games/match.py','--plan',a.plan.resolve(),
                             '--stage',phase,'--index',str(index),'--output',folder/'game']
                    result=parallel.run_logged(command,folder,lane,timeout=plan['maxGameSeconds'],slot_fd=fd)
                    if result['returncode']!=0:raise RuntimeError(spec['id']+' failed; scored outcome preserved')
                    assert result['peakProcessTreeRssBytes']<plan['resources']['rssGateGiB']*1024**3
                    assert read(folder/'game/audit.json')['passed']
                    return dict(index=index,id=spec['id'],stage=phase,lane=lane,ok=True)
                def publish(row):
                    attempts.append(dict(stage=phase,**row) if 'stage' not in row else row)
                    index=row.get('index',row.get('spec'));spec=plan[phase][index]
                    path=out/spec['id']/'game/summary.json'
                    if path.exists():summaries.append(read(path))
                    progress('running '+phase)
                progress('starting '+phase)
                rows=schedule(specs,hw['lanes'][:min(len(specs),len(hw['lanes']))],run,publish)
                assert len(rows)==len(specs) and all(r['ok'] for r in rows),phase+' stopped for review'
                if phase=='safety':
                    active=0
                    for spec in plan[phase]:
                        audit=read(out/spec['id']/'game/audit.json')
                        color='white' if spec['white'] else 'black'
                        active+=audit['decisionAudit'][color]['completedPrunes']>0
                    assert active>=4,'Corrected prune did not complete in four safety games'
                save(out/(phase+'-complete.json'),dict(passed=True,games=len(rows),strengthEvidence=phase=='screen'))
            from benchmarks.continual_search.startup_admission import audit as startup_audit
            startup=startup_audit(sorted(out.glob('*/game/startup-admission.jsonl')),plan['resources']['startupSlots'])
            assert startup['initializations']==2*(len(plan['safety'])+len(plan['screen']))
            save(out/'startup-admission-audit.json',startup)
            verify();results={}
            for opponent in ('fogitos-v5',):
                games=[g for g in summaries if g['stage']=='screen' and g['opponent']==opponent]
                assert len(games)==24 and sum(g['white'] for g in games)==12 and not any(g['failure'] for g in games)
                points=sum(g['score'] for g in games)
                results[opponent]=dict(games=24,points=points,wins=sum(g['score']==1 for g in games),
                    draws=sum(g['score']==.5 for g in games),losses=sum(g['score']==0 for g in games),
                    advanced=points>=plan['minimumPoints'],forfeits=0)
            save(out/'gate.json',dict(completed=True,clean=True,results=results,
                advanced=all(r['advanced'] for r in results.values()),confirmationLaunched=False,defaultChanged=False,
                arenaUpload=False,topFiveEstablished=False))
            progress('completed')
        except BaseException as exc:
            failed=True;save(out/'failure.json',dict(error=repr(exc)))
            progress('failed; preserve results, no rerun');raise
        finally:
            save(out/'inputs-after.json',verify())
            save(out/'terminal.json',dict(failed=failed,completedAt=datetime.now(timezone.utc).isoformat(),
                                         seconds=time.monotonic()-started,defaultChanged=False))


if __name__=='__main__':main()
