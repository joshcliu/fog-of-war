"""Fresh root-weighting qualification. Games use the unchanged release only."""
import argparse
from datetime import datetime,timezone
import json
import math
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.submission_analysis.root_likelihood_diagnostic import read,sha,save
from benchmarks.submission_analysis.root_likelihood_review import review as independent_review
from benchmarks.inventory_learning.study import process_tree
from benchmarks.compute_slot import compute_slot


def model_gates(spec,analysis):
    assert analysis['passedExecution'] and analysis['privateRedactionPassed'] and analysis['truthOnlyPosthoc']
    assert len(spec['modelNames']) == 2 and len(set(spec['modelNames'])) == 2
    metrics=analysis['metrics']; rows={}
    for field in ('hiddenBrier','occupiedBrier','presentPlacementNll'):
        m=metrics[field]
        assert isinstance(m['groups'],int) and isinstance(m['contexts'],int) and m['groups']>=0 and m['contexts']>=0
        for name in ('uniform','structure',*spec['modelNames']):
            assert math.isfinite(m['values'][name]['mean']) and m['values'][name]['mean']>=0
    for name in spec['modelNames']:
        hidden=metrics['hiddenBrier']['values']; occupied=metrics['occupiedBrier']['values']; nll=metrics['presentPlacementNll']['values']
        checks={}
        for baseline in ('uniform','structure'):
            gain=hidden[name]['gainVs'+baseline]
            assert all(math.isfinite(x) for x in (gain['mean'],*gain['paired95'])) and len(gain['paired95'])==2
            assert gain['paired95'][0]<=gain['paired95'][1]
            checks['hiddenGainVs'+baseline]=gain['mean']>=spec['minimumRelativeHiddenBrierGain']*hidden[baseline]['mean'] and hidden[baseline]['mean']>0
            checks['positiveIntervalVs'+baseline]=gain['paired95'][0]>0
            checks['occupiedNoWorseVs'+baseline]=occupied[name]['mean']<=occupied[baseline]['mean']
            checks['presentNllNoWorseVs'+baseline]=nll[name]['mean']<=nll[baseline]['mean']
        rows[name]=dict(passed=all(checks.values()),checks=checks)
    coverage=(metrics['hiddenBrier']['groups']>=spec['minimumPairs']
        and metrics['hiddenBrier']['contexts']>=spec['minimumContexts']
        and metrics['presentPlacementNll']['contexts']>=spec['minimumPresentContexts'])
    return dict(passed=coverage and all(r['passed'] for r in rows.values()),coverage=coverage,models=rows)


def seal_collection(plan):
    spec=read(ROOT/plan['collectionPlan']);folder=ROOT/spec['output']
    assert read(folder/'gate.json')['releaseIntegrityPassed'] and not read(folder/'terminal.json')['failed']
    assert read(folder/'inputs-before.json')==read(folder/'inputs-after.json')
    files=[folder/name for name in ('protocol.json','gate.json','terminal.json','inputs-before.json','inputs-after.json')]
    for game in spec['games']:
        base=folder/game['id']/'game'
        summary=read(base/'summary.json')
        assert all(summary[k]==v for k,v in game.items()) and summary['failure'] is None
        assert read(base/'audit.json')['passed']
        files.extend(base/name for name in ('summary.json','audit.json','replay.json','candidate.jsonl','opponent.jsonl','commands.json','spec.json','isolation.json'))
    return {str(p.relative_to(ROOT)):sha(p) for p in files}


def run_stage(command,folder,timeout):
    folder.mkdir(exist_ok=False);start=time.monotonic();child=None;peak=0;failure=None
    with (folder/'stdout.txt').open('x') as stdout,(folder/'stderr.txt').open('x') as stderr:
        child=subprocess.Popen(list(map(str,command)),cwd=ROOT,stdout=stdout,stderr=stderr,start_new_session=True)
        try:
            while child.poll() is None:
                rss,_=process_tree(child.pid);peak=max(peak,rss)
                if time.monotonic()-start>timeout:raise TimeoutError('Qualification stage wall limit')
                time.sleep(.25)
            if child.returncode:raise RuntimeError('Qualification stage exited '+str(child.returncode))
        except BaseException as error:
            failure=repr(error)
            _,owned=process_tree(child.pid);groups={child.pid}
            for pid in owned:
                try:groups.add(os.getpgid(pid))
                except ProcessLookupError:pass
            groups.discard(os.getpgrp())
            for group in groups:
                try:os.killpg(group,signal.SIGKILL)
                except ProcessLookupError:pass
            child.wait();raise
        finally:
            save(folder/'execution.json',dict(command=list(map(str,command)),pid=child.pid,
                returncode=child.poll(),failure=failure,seconds=time.monotonic()-start,peakRssBytes=peak))


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--plan',type=Path,required=True)
    args=parser.parse_args();plan=read(args.plan);out=ROOT/plan['output'];out.mkdir(exist_ok=False)
    start=time.monotonic();failed=True
    def verify():
        actual={p:sha(ROOT/p) for p in {**plan['hashes'],**plan['remoteHashes']}}
        assert actual=={**plan['hashes'],**plan['remoteHashes']};return actual
    def progress(stage):
        temporary=out/'progress.tmp';temporary.write_text(json.dumps(dict(stage=stage,checkedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-start)))
        temporary.replace(out/'progress.json')
    try:
        save(out/'protocol.json',plan);save(out/'inputs-before.json',verify())
        collection_pins=None
        for stage,key,python,timeout in (
            ('portable-linux','portablePlan',plan['python'],600),
            ('fresh-games','collectionPlan',plan['gamePython'],plan['collectionWallSeconds']),
            ('closed-predictions','analysisPlan',plan['python'],1200)):
            child_plan=read(ROOT/plan[key]);progress(stage)
            run_stage([ROOT/python,'-B','-u',ROOT/child_plan['runner'],'--plan',ROOT/plan[key]],out/(stage+'-worker'),timeout)
            verify()
            if stage=='portable-linux':assert read(ROOT/child_plan['output']/'review.json')['passed']
            elif stage=='fresh-games':
                assert not read(ROOT/child_plan['output']/'terminal.json')['failed']
                assert read(ROOT/child_plan['output']/'gate.json')['releaseIntegrityPassed']
                collection_pins=seal_collection(plan);save(out/'collection-sealed.json',collection_pins)
        assert collection_pins==seal_collection(plan)
        progress('independent-review')
        with compute_slot(plan['id']+'-review'):
            child=read(ROOT/plan['analysisPlan']);analysis=read(ROOT/child['output']/'review.json')
            independent=independent_review(dict(studyOutput=child['output']));assert independent['passed']
            save(out/'independent-review.json',independent)
            gate=model_gates(plan['gate'],analysis)
            gate.update(qualifiedForNextIntegrationDesign=gate['passed'],newPlayingPolicy=False,
                generationGateChanged=False,defaultChanged=False,arenaUpload=False,automaticStrengthGames=False)
            save(out/'gate.json',gate)
        assert collection_pins==seal_collection(plan)
        save(out/'inputs-after.json',verify());failed=False;progress('completed')
    except BaseException as error:
        save(out/'failure.json',dict(error=repr(error)));progress('failed-preserve-results');raise
    finally:
        save(out/'terminal.json',dict(failed=failed,completedAt=datetime.now(timezone.utc).isoformat(),seconds=time.monotonic()-start))


if __name__=='__main__':main()
