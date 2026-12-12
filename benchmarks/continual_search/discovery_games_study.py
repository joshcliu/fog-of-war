"""Parallel frozen directed/random discovery and Fogitos v5 full-game comparison."""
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
    ap.add_argument('--contracts',action='store_true');ap.add_argument('--output',type=Path)
    a=ap.parse_args();plan=read(a.plan)
    if a.contracts:
        folder=ROOT/plan['build']/'candidate'
        sys.path[:0]=[str(folder/'native'),str(folder/'source/src')]
        from benchmarks.misty_resolve_throughout.configuration import configure
        configure(ROOT/plan['stockfish'],enabled=True)
        from benchmarks.continual_search.discovery_game_audit import contracts
        from benchmarks.continual_search.startup_admission import contracts as startup_contracts
        from benchmarks.continual_search.discovery_capacity_contract import contracts as capacity_contracts
        result=contracts();result['startupAdmission']=startup_contracts(a.output/'startup-contracts')
        result['capacity']=capacity_contracts(plan,a.output/'capacity-contract.json')
        save(a.output/'result.json',result);return
    from benchmarks.compute_slot import compute_slot
    from benchmarks.continual_search.resources import hardware
    from benchmarks.misty_issue_combination.parallel_remainder import schedule
    import benchmarks.sketch5_parallel as parallel
    assert plan['status']=='registered';started=time.monotonic()
    with compute_slot(plan['id']) as fd:
        out=ROOT/plan['output'];out.mkdir(exist_ok=False);save(out/'protocol.json',plan)
        manifest=read(ROOT/plan['buildManifest']);pins=dict(plan['hashes'])
        for mapping in (plan['remoteHashes'],manifest['hashes']):
            for p,h in mapping.items():
                assert p not in pins or pins[p]==h; pins[p]=h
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
        assert prerequisite['studyGatePassed'] and prerequisite['resourceLimitMet']
        assert read(ROOT/plan['nativeQualificationReview'])['normalStartupQualified']
        save(out/'frozen-manifest.json',dict(hashes=pins,protocolSha256=sha(a.plan),
            qualifiedNativeSha256s={p:h for p,h in manifest['hashes'].items() if '/candidate/native/' in p and p.endswith('.so')},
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
            ex=parallel.run_logged([python,__file__,'--plan',a.plan.resolve(),'--contracts','--output',out/'contracts'],
                out/'contracts',0,timeout=60,slot_fd=fd)
            assert ex['returncode']==0 and read(out/'contracts/result.json')['passed']
            for phase in ('safety','screen'):
                specs=list(range(len(plan[phase])))
                def run(index,lane):
                    assert time.monotonic()-started<plan['wallSeconds']-plan['maxGameSeconds'],'Study wall guard'
                    spec=plan[phase][index];folder=out/spec['id']
                    command=[python,ROOT/'benchmarks/continual_search/discovery_game_match.py','--plan',a.plan.resolve(),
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
                save(out/(phase+'-complete.json'),dict(passed=True,games=len(rows),strengthEvidence=phase=='screen'))
            from benchmarks.continual_search.startup_admission import audit as startup_audit
            startup=startup_audit(sorted(out.glob('*/game/startup-admission.jsonl')),plan['resources']['startupSlots'])
            assert startup['initializations']==2*(len(plan['safety'])+len(plan['screen']))
            save(out/'startup-admission-audit.json',startup)
            verify();results={}
            for opponent in ('random','fogitos-v5'):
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
