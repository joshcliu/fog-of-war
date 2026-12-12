"""Fresh frozen-v5 replication and matched factorial screens on Sketch5."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import gzip
import json
from pathlib import Path
import random
import shutil
import statistics
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]

from benchmarks.clock_followup.variants import build, sha
from benchmarks.continual_search.resources import hardware
from benchmarks.guard_monotonic_games import run as bounded
from benchmarks.misty_issue_combination.parallel_remainder import schedule
from benchmarks.paper_clock import study as parent
from benchmarks.paper_clock.package import prepare
from benchmarks.submission_composition.study import unpack

BASE = 'clock32'
OPPONENT = 'v5'


def read(path):
    return json.loads(path.read_text())


def specs(plan, stage):
    games = []
    for arm, settings in plan['arms'].items():
        start = plan['matchSeed'] if stage == 'match' else plan['safetySeed']
        pairs = settings['games']//2 if stage == 'match' else 1
        for seed in range(start, start+pairs):
            for color in ('white','black'):
                games.append(dict(panel=arm, stage=stage, seed=seed, color=color,
                                  id=f'{arm}-{seed}-{color}'))
    random.Random(plan['orderingSeed'] + int(stage=='match')).shuffle(games)
    return games


def packages(plan, out, target):
    target.mkdir()
    reference = target/'v5'
    unpack(ROOT/plan['release'], reference, plan['remoteHashes'][plan['release']])
    exact = target/BASE
    prepare(ROOT/plan['clockArchive'], plan['remoteHashes'][plan['clockArchive']], exact)
    receipt = {BASE: dict(manifest=sha(exact/'package-manifest.json'), changed=[])}
    if receipt[BASE]['manifest'] != plan['candidateManifest'] or sha(reference/'package-manifest.json')!=plan['v5Manifest']:
        raise ValueError('Frozen player fingerprint differs from the original 24-game comparison')
    for arm, settings in plan['arms'].items():
        if arm != BASE:
            receipt[arm]=build(exact,target/arm,settings['roots'],settings['settle'])
    for arm in plan['arms']:
        if receipt[arm]['manifest'] != plan['expectedManifests'][arm]:
            raise ValueError('Study variant fingerprint mismatch: '+arm)
        # Supply the unmodified parent referee harness with its usual file layout.
        layout=out/'actors'/arm
        (layout/'packages').mkdir(parents=True)
        (layout/'packages'/'clock').symlink_to(target/arm, target_is_directory=True)
        (layout/'packages'/'v5').symlink_to(reference, target_is_directory=True)
        (layout/'startup-slots').symlink_to(out/'startup-slots',target_is_directory=True)
    parent.save(out/'build.json', receipt)


def audit_actor(plan, game, destination):
    arm=game['panel']; side=game['color']; settings=plan['arms'][arm]
    metrics=destination/(side+'.jsonl.gz')
    with gzip.open(metrics,'rt') as stream:
        rows=[json.loads(s) for s in stream]
    clocks=[r['searchClock'] for r in rows if r.get('searchClock')]
    assert all(c['seconds']==4 for c in clocks)
    assert all(len(r['roots'])<=settings['roots'] for r in rows)
    large=sum(len(r['roots'])>32 for r in rows)
    settled=[c for c in clocks if c.get('settlePasses',0)>0]
    assert all(('settlePasses' in c)==settings['settle'] for c in clocks)
    assert all(c['expansions']==c['expansionsAtSettle'] for c in settled)
    return dict(decisions=len(rows), entered=len(clocks), over32Roots=large, settledTurns=len(settled),
                totalPasses=sum(c['iterations'] for c in clocks), newLeaves=sum(c['expansions'] for c in clocks),
                settlePasses=sum(c['settlePasses'] for c in settled))


def play(plan, destination):
    spec=read(destination/'spec.json')
    layout=Path(plan['output'])/'actors'/spec['panel']
    config=dict(plan, output=str(layout), panels={spec['panel']:dict(candidate='4',opponent=OPPONENT,clock=[180,2])})
    parent.play(config,spec,destination)
    row=read(destination/'score.json')
    for name,label in [('4',spec['panel']),('v5','v5')]:
        row['actors'][name]['identity']=plan['v5Manifest'] if label=='v5' else plan['expectedManifests'][label]
    row['measured']=audit_actor(plan,spec,destination)
    parent.save(destination/'score.json',row)


def interval(values):
    if len(values)<2:
        return None
    rng=random.Random(86677)
    means=sorted(statistics.mean(rng.choices(values,k=len(values))) for _ in range(5000))
    return [means[124],means[4874]]


def report(plan, rows, final=False):
    results={}; pair_means={}
    for arm, requirements in plan['arms'].items():
        group=[r for r in rows if r['panel']==arm and r['stage']=='match']
        counted=[r for r in group if r.get('points') is not None]
        pairs={}
        for r in counted:
            pairs.setdefault(r['seed'],{})[r['color']]=r['points']
        pair_means[arm]={seed:sum(colors.values())/2 for seed,colors in pairs.items() if len(colors)==2}
        counts=Counter(r['points'] for r in counted)
        results[arm]=dict(games=len(counted),planned=requirements['games'],points=sum(r['points'] for r in counted),
                          wins=counts[1],draws=counts[.5],losses=counts[0],
                          forfeits=sum(bool(r.get('failedSide')) for r in group),
                          auditFailures=sum(not r['ok'] for r in group),completePairs=len(pair_means[arm]))
        if final:
            metrics=Counter()
            for r in group: metrics.update(r.get('measured',{}))
            results[arm].update(measured=dict(metrics),paired95=interval(list(pair_means[arm].values())))
    if final:
        primary=results[BASE]
        primary['passesReplicationRule']=bool(primary['games']==primary['planned'] and
            not primary['forfeits'] and not primary['auditFailures'] and primary['points']>=30
            and primary['paired95'] and primary['paired95'][0]>.5)
        for arm in results.keys()-{BASE}:
            shared=sorted(pair_means[arm].keys() & pair_means[BASE].keys())
            gains=[pair_means[arm][s]-pair_means[BASE][s] for s in shared]
            screen=results[arm]
            screen['vsMatchedControl']=dict(pairs=len(shared),pointsDifference=2*sum(gains),fraction95=interval(gains))
            activity=screen['measured']
            activated=((plan['arms'][arm]['roots']==32 or activity.get('over32Roots',0)>0) and
                       (not plan['arms'][arm]['settle'] or activity.get('settledTurns',0)>0))
            screen['passesScreenRule']=bool(len(shared)==12 and screen['games']==24 and
                screen['points']>=15 and sum(gains)>0 and activated and not screen['forfeits']
                and not screen['auditFailures'] and not primary['forfeits'] and not primary['auditFailures'])
    return results


def main(plan_path):
    p=read(plan_path)
    out=ROOT/p['output']; out.mkdir(exist_ok=False)
    shutil.copyfile(plan_path, out/'protocol.json')
    for name,expected in {**p['hashes'],**p['remoteHashes']}.items():
        if sha(ROOT/name)!=expected: raise ValueError('Source or artifact mismatch: '+name)
    slots=out/'startup-slots'; slots.mkdir()
    for i in range(4): (slots/str(i)).touch(exist_ok=False)
    packages(p,out,out/'packages')
    allocation=hardware(p['resources'],p['resources']['maximumWorkers'])
    bounded.LANES=allocation['lanes']
    parent.save(out/'allocation.json',allocation)
    all_rows = []
    def publish(row):
        if 'spec' in row and 'panel' not in row:
            row.update(row['spec'])
        all_rows.append(row)
        with (out/'completed.jsonl').open('a') as handle:
            handle.write(json.dumps(row)+'\n')
        parent.save(out/'progress.json',dict(checkedAt=datetime.now(timezone.utc).isoformat(),stages=report(p,all_rows)))
        if not row['ok']: print('Stopped admission:',row,flush=True)
    def run(spec,lane):
        directory=out/spec['stage']/spec['id']; directory.mkdir(parents=True,exist_ok=False)
        parent.save(directory/'spec.json',spec)
        rc=bounded.run_logged([sys.executable,'-B',__file__,'--plan',str(plan_path),'--game',str(directory)],
                              directory/'worker',lane,timeout=3600)
        path=directory/'score.json'
        row=read(path) if path.exists() else dict(**spec,ok=False,points=None)
        if rc['returncode']:
            row['ok']=False
            replay=directory/'replay.json.gz'
            if replay.is_file():
                with gzip.open(replay,'rt') as f: official=json.load(f)
                row['officialResult']=official['result']
                # Preserve a genuine referee startup forfeit even if telemetry never opened.
                if official.get('failedSide') and official['result'] in ('1-0','0-1'):
                    row['points']=float((official['result']=='1-0')==(spec['color']=='white'))
                    row['failedSide']=official['failedSide']
        return row
    safe=schedule(specs(p,'safety'),bounded.LANES,run,publish)
    eligible=[]
    for arm in p['arms']:
        games=[r for r in safe if r.get('panel')==arm]
        if len(games)!=2 or not all(r['ok'] and not r.get('failedSide') for r in games): continue
        if not all(r['measured']['entered'] for r in games): continue
        if p['arms'][arm]['settle'] and not sum(r['measured']['settledTurns'] for r in games): continue
        eligible.append(arm)
    parent.save(out/'safety.json',dict(eligible=eligible,rows=safe))
    if BASE not in eligible: raise RuntimeError('Frozen candidate failed readiness')
    print('Qualified arms:',eligible,flush=True)
    roster=[s for s in specs(p,'match') if s['panel'] in eligible]
    finished=schedule(roster,bounded.LANES,run,publish)
    parent.save(out/'summary.json',report(p,all_rows,final=True))
    if len(eligible)!=len(p['arms']) or len(finished)!=len(roster) or any(not r['ok'] for r in finished):
        raise RuntimeError('Incomplete or unaudited cohort; all attempts retained')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--plan',required=True,type=Path); parser.add_argument('--game',type=Path)
    args=parser.parse_args()
    if args.game: play(read(args.plan),args.game)
    else: main(args.plan.resolve())
