"""Revalidate the evidence-selected, byte-identical release; never select new flags."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import stat
import sys
import time
import zipfile

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]


def read(path): return json.loads(Path(path).read_text())
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()
def save(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x') as handle: json.dump(value, handle, indent=2); handle.write('\n')


def unpack(archive, destination, digest):
    assert sha(archive) == digest
    destination.mkdir(exist_ok=False)
    with zipfile.ZipFile(archive) as source:
        infos = source.infolist(); names = [i.filename for i in infos]
        assert len(names) == len(set(names)) and source.testzip() is None
        manifest = json.loads(source.read('package-manifest.json'))
        assert set(names) == set(manifest['files']) | {'package-manifest.json'}
        assert archive.stat().st_size < 128*1024**2
        assert sum(i.file_size for i in infos) < 512*1024**2
        for item in infos:
            name = PurePosixPath(item.filename)
            assert not name.is_absolute() and '..' not in name.parts
            assert not stat.S_ISLNK(item.external_attr >> 16)
            data = source.read(item)
            if item.filename != 'package-manifest.json':
                assert manifest['files'][item.filename] == dict(sha256=hashlib.sha256(data).hexdigest(), bytes=len(data))
            target = destination/item.filename
            target.parent.mkdir(parents=True, exist_ok=True); target.write_bytes(data)
            target.chmod((item.external_attr >> 16) & 0o777)
    return manifest


def play(plan, index):
    from unittest.mock import patch
    import referee
    from benchmarks.misty_validation.contracts import command_for
    from benchmarks.misty_goal_roster.match import closed_audit
    from benchmarks.misty_rules_baselines.turn_isolation import isolated_bot
    from benchmarks.continual_search.startup_admission import limited_bot
    from benchmarks.misty_soft_selection.startup_contract import audit_startup
    spec = plan['games'][index]; out = ROOT/plan['output']/spec['id']/'game'; out.mkdir(exist_ok=False)
    package = ROOT/plan['output']/'package'; python = ROOT/plan['python']
    roster = read(ROOT/plan['rosterPlan']); manifest = read(ROOT/roster['manifest'])
    candidate = [str(python), '-I', '-S', '-B', str(package/'launch.py'),
                 '--seed', str(spec['seed']), '--metrics', str(out/'candidate.jsonl')]
    opponent_spec = roster['bots'][spec['opponent']]
    opponent_root = ROOT/roster['opponentCheckout'] if opponent_spec['kind']=='bounded-misty' else ROOT
    opponent = command_for(opponent_root, opponent_spec, manifest, spec['seed']+1000000, out/'opponent.jsonl')
    commands = [candidate, opponent] if spec['color']=='white' else [opponent, candidate]
    names = ['Evidence-selected Fogitos release', opponent_spec['label']]
    if spec['color']=='black': names.reverse()
    save(out/'commands.json', commands); save(out/'spec.json', spec)
    isolation = []; started = time.monotonic(); clock = plan['clocks'][spec['stage']]
    bot = limited_bot(isolated_bot(referee.Bot, isolation), ROOT/plan['output']/'startup-slots',
                      plan['resources']['startupSlots'], out/'startup-admission.jsonl', 300)
    try:
        with patch.object(referee, 'Bot', bot):
            replay = referee.run_match(*commands, base=clock['base'], increment=clock['increment'],
                max_plies=clock['maxPlies'], match_id=spec['id'], white_name=names[0], black_name=names[1])
    finally: save(out/'isolation.json', isolation)
    save(out/'replay.json', replay)
    result = replay['result']
    score = None if result=='*' else .5 if result=='1/2-1/2' else float(result==('1-0' if spec['color']=='white' else '0-1'))
    game = dict(**spec, result=result, reason=replay['reason'], score=score,
                failure=replay.get('failedSide'), plies=len(replay['frames'])-1, seconds=time.monotonic()-started)
    save(out/'summary.json', game)  # Preserve scored failures before auditing.
    try:
        groups = [[json.loads(s) for s in (out/(name+'.jsonl')).read_text().splitlines()]
                  for name in ('candidate','opponent')]
        report = closed_audit(replay, groups, game, [roster['bots']['candidate'], opponent_spec], clock)
        assert replay['reason'] != 'Move limit reached'
        report['startup'] = audit_startup(replay)
        candidate_rows = groups[0]
        assert all(r['arenaLogging']['droppedRecords']==0 and r['arenaLogging']['seconds']<.05 for r in candidate_rows)
        launch = read((out/'candidate.jsonl').with_suffix('.launch.json'))
        assert launch['isolated'] and not launch['globalSitePackages']
        assert launch['featureFlags']==['FOW_EQ_SEED_ONCE=1','FOW_EQ_CF_REACH=1']
        frozen = [row for row in isolation if row['operation']=='freeze']
        assert frozen and all(row['sampledRssBytes']<plan['resources']['rssGateGiB']*1024**3 for row in frozen)
        assert all(all('T' in proc['state'] or 'Z' in proc['state'] for proc in row['processes']) for row in frozen)
        # The arena may retain only a tail; validate the available compressed records.
        sys.path.insert(0, str(package))
        from arena_logging import decode_line
        decoded = []
        for text in replay.get('privateDiagnostics', {}).values():
            if not isinstance(text, str): continue
            for line in text.splitlines():
                if line.startswith('FOWTRACE '):
                    try: decoded.append(decode_line(line))
                    except (ValueError, KeyError): pass  # Rolling tail may begin in a line.
        assert any(row.get('event')=='decision' for row in decoded)
        report.update(passed=True, candidateDecisions=len(candidate_rows),
            candidateEmergencyDecisions=sum(r['source']=='emergency' for r in candidate_rows),
            candidateEmptyBeliefDecisions=sum(r['currentWorlds']==0 for r in candidate_rows),
            candidateErrorCounts=dict(Counter(r['error'] for r in candidate_rows if r['error'])),
            maxCandidateDecisionSeconds=max(r['decisionSeconds'] for r in candidate_rows),
            maxBotRssBytes=max(row['sampledRssBytes'] for row in frozen), decodedTailRecords=len(decoded))
        save(out/'audit.json', report)
    except BaseException as exc:
        save(out/'audit-failure.json', dict(error=repr(exc))); raise
    print(json.dumps(game), flush=True)


def study(plan, path):
    from benchmarks.compute_slot import compute_slot
    from benchmarks.continual_search.resources import hardware
    from benchmarks.misty_issue_combination.parallel_remainder import schedule, scheduler_contracts
    import benchmarks.guard_monotonic_games.run as parallel
    from benchmarks.continual_search.startup_admission import audit as audit_startups
    with compute_slot(plan['id']) as fd:
        out = ROOT/plan['output']; out.mkdir(exist_ok=False); save(out/'protocol.json', plan)
        started = time.monotonic(); failed = True; summaries = []; attempts = []
        pins = {**plan['hashes'], **plan['remoteHashes']}
        roster = read(ROOT/plan['rosterPlan'])
        for name, digest in roster['frozenOpponentFiles'].items():
            actual = Path(roster['opponentCheckout'])/name if name.startswith('benchmarks/') else Path(name)
            pins[str(actual)] = digest
        installation = read(ROOT/roster['manifest'])
        for name, digest in installation['expectedFilesSha256'].items():
            if name.startswith('.build/'): pins[name] = digest
        pins[str((ROOT/plan['python']).resolve().relative_to(ROOT))] = sha((ROOT/plan['python']).resolve())
        def verify():
            for name, digest in pins.items(): assert sha(ROOT/name)==digest, name
            return pins
        def progress(status):
            parallel.save(out/'progress.json', dict(status=status, checkedAt=datetime.now(timezone.utc).isoformat(),
                games=summaries, attempts=attempts, workers=len(parallel.LANES), partial=status!='completed'))
        try:
            verify()
            manifest = unpack(ROOT/plan['archive'], out/'package', plan['archiveSha256'])
            for name, item in manifest['files'].items(): pins[str((out/'package'/name).relative_to(ROOT))]=item['sha256']
            save(out/'inputs-before.json', verify())
            save(out/'contracts.json', scheduler_contracts())
            hw = hardware(plan['resources'], plan['resources']['maximumWorkers']); save(out/'hardware.json', hw)
            parallel.LANES = hw['lanes']; os.sched_setaffinity(0,{c for lane in parallel.LANES for c in lane})
            slots=out/'startup-slots'; slots.mkdir()
            for i in range(plan['resources']['startupSlots']): (slots/str(i)).touch()
            for phase in ('safety', 'population'):
                indices = [i for i,s in enumerate(plan['games']) if s['stage']==phase]
                def run(index,lane):
                    assert time.monotonic()-started < plan['wallSeconds']-plan['maxGameSeconds']
                    spec=plan['games'][index]; folder=out/spec['id']
                    execution=parallel.run_logged([ROOT/plan['python'],'-B',Path(__file__).resolve(),
                        '--plan',path.resolve(),'--game',str(index)],folder,lane,timeout=plan['maxGameSeconds'],slot_fd=fd)
                    assert execution['returncode']==0, spec['id']+' failed; preserve outcome'
                    assert read(folder/'game/audit.json')['passed']
                    return dict(index=index,id=spec['id'],ok=True,lane=lane)
                def publish(row):
                    attempts.append(row); index=row.get('index',row.get('spec')); spec=plan['games'][index]
                    file=out/spec['id']/'game/summary.json'
                    if file.exists(): summaries.append(read(file))
                    progress('running '+phase)
                progress('starting '+phase)
                rows=schedule(indices,parallel.LANES[:min(len(indices),len(parallel.LANES))],run,publish)
                assert len(rows)==len(indices) and all(row['ok'] for row in rows), 'Stop for review; no rerolls'
            start_audit=audit_startups(sorted(out.glob('*/game/startup-admission.jsonl')),plan['resources']['startupSlots'])
            assert start_audit['initializations']==2*len(plan['games']);save(out/'startup-audit.json',start_audit)
            totals={}
            for opponent in plan['opponents']:
                rows=[r for r in summaries if r['stage']=='population' and r['opponent']==opponent]
                assert len(rows)==24 and sum(r['color']=='white' for r in rows)==12
                assert not any(r['failure'] for r in rows)
                totals[opponent]=dict(games=24,points=sum(r['score'] for r in rows),
                    wins=sum(r['score']==1 for r in rows),draws=sum(r['score']==.5 for r in rows),
                    losses=sum(r['score']==0 for r in rows),forfeits=0)
            save(out/'gate.json',dict(completed=True,releaseIntegrityPassed=True,results=totals,
                populationThresholdPassed=all(r['points']>=15 for r in totals.values()),
                newlyImprovedPolicy=False,confirmationPassed=False,topFiveEstablished=False,
                selectedBeforeTesting=True,archiveSha256=plan['archiveSha256'],defaultChanged=False,arenaUpload=False))
            failed=False;progress('completed')
        except BaseException as exc:
            save(out/'failure.json',dict(error=repr(exc)));progress('failed; preserve all results');raise
        finally:
            save(out/'inputs-after.json',verify())
            save(out/'terminal.json',dict(failed=failed,seconds=time.monotonic()-started,
                completedAt=datetime.now(timezone.utc).isoformat()))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--game',type=int)
    args=p.parse_args();plan=read(args.plan)
    if args.game is None: study(plan,args.plan)
    else: play(plan,args.game)
