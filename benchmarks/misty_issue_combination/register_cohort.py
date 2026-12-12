"""Freeze the A/B/AB screen only after completed safety and a fresh idle status.

Standard-library provenance/registration only: no bot import, engine, build,
test, network call, upload or dispatch. Existing protocols are never overwritten.
"""
import argparse
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GROWTH = 'sketch5-controlled-growth-safety-2026-11-09-v1'
TACTICAL = 'sketch5-tactical-refresh-safety-2026-11-09-v3'
SAFETY_REPORTS = {GROWTH: 'closed-inspection.json', TACTICAL: 'terminal-review-v3.json'}


def read(path): return json.loads(Path(path).read_text())
def sha(path): return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def integers(value):
    if type(value) is int: yield value
    elif isinstance(value, dict):
        for child in value.values(): yield from integers(child)
    elif isinstance(value, list):
        for child in value: yield from integers(child)


def qualification(root=ROOT):
    """Read completed safety evidence without registering, uploading or running bots."""
    plans = [read(root/'benchmarks/plans'/(job+'.json')) for job in (GROWTH, TACTICAL)]
    hashes = {}
    for plan in plans:
        for path, digest in plan['hashes'].items():
            assert path not in hashes or hashes[path] == digest
            assert sha(root/path) == digest, path
            hashes[path] = digest
    reviews = {}; review_paths = {}
    def identity(game): return (game.get('arm', 'a'), game['stage'], game['seed'], game['color'])
    for job, expected in ((GROWTH, 8), (TACTICAL, 16)):
        output = root/'results'/job
        review_path = output/SAFETY_REPORTS[job]; review = read(review_path)
        gate = read(output/'gate.json'); progress = read(output/'progress.json')
        assert review['passed'] and len(review['games']) == expected
        assert review['candidateForfeits'] == review['opponentForfeits'] == 0
        assert gate['safetyGatePassed'] and progress['partial'] is False
        assert len(progress['games']) == len(gate['games']) == expected
        assert gate['games'] == progress['games'], 'Safety gate/ledger mismatch'
        audited = {identity(g): g for g in review['games']}
        assert len(audited) == expected, 'Duplicate audited safety game'
        assert set(audited) == {identity(g) for g in progress['games']}
        for game in progress['games']:
            assert game['failure'] is None
            assert all(audited[identity(game)][k] == game[k] for k in ('score', 'reason', 'plies'))
        for path, digest in review['evidenceHashes'].items(): assert sha(root/path) == digest, path
        reviews[job] = review; review_paths[job] = review_path
    assert read(root/'results'/TACTICAL/'gate.json')['eligibleArms'] == ['b', 'ab']
    assert all(sum(g['arm'] == arm for g in reviews[TACTICAL]['games']) == 8 for arm in ('b', 'ab'))
    private_path = root/'results'/TACTICAL/'private-review-complete.json'
    private = read(private_path)
    assert private['closedGames'] == 16 and private['partial'] is False and private['engineCalls'] == 0
    assert sha(root/'benchmarks/misty_tactical_refresh/private_safety_review.py') == private['analysisSourceSha256']
    for path, digest in private['evidenceHashes'].items(): assert sha(root/path) == digest, path
    assert private['evidenceHashes'] == reviews[TACTICAL]['evidenceHashes'], 'Different private review cohort'
    return plans, hashes, reviews, review_paths, private_path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--remote-status', type=Path, required=True)
    parser.add_argument('--protocol', type=Path, required=True)
    parser.add_argument('--seed-start', type=int, required=True)
    args = parser.parse_args(); now = datetime.now(timezone.utc)
    protocol = args.protocol.resolve()
    assert protocol.parent == ROOT/'benchmarks/plans' and not protocol.exists()
    name = protocol.stem; assert name.startswith('sketch5-misty-issue-cohort-')
    assert not (ROOT/'results'/name).exists() and not (ROOT/'results/remote-jobs'/name).exists()
    status = read(args.remote_status)
    age = (now-datetime.fromisoformat(status['checkedAt'])).total_seconds()
    assert 0 <= age <= 120, 'Need fresh authenticated status'
    assert status['host'] == 'sketch5.csail.mit.edu'
    assert all(row.get('processPresent') is False for row in status['jobs']), 'Remote source may be owned'
    terminal = {row['id']: row for row in status['jobs']}
    assert name not in terminal, 'Remote job ID already exists'
    for job in (GROWTH, TACTICAL):
        assert terminal[job]['status'] == 'completed' and terminal[job]['exitCode'] == 0
    plans, hashes, reviews, review_paths, private_path = qualification()
    review_files = {}
    for job in (GROWTH, TACTICAL):
        destination = ROOT/'benchmarks/misty_issue_combination/review-inputs'/(job+'-closed.json')
        destination.parent.mkdir(parents=True, exist_ok=True)
        data = review_paths[job].read_bytes()
        if destination.exists(): assert destination.read_bytes() == data
        else:
            with destination.open('xb') as stream: stream.write(data)
        review_files[job] = str(destination.relative_to(ROOT))
    private_helper = 'benchmarks/misty_tactical_refresh/private_safety_review.py'
    # Local post-decision reports must use an uploadable input-copy path;
    # remote_compute deliberately never uploads results/sketch5-* outputs.
    private_copy = ROOT/'benchmarks/misty_issue_combination/review-inputs'/(TACTICAL+'-private-closed.json')
    if private_copy.exists(): assert private_copy.read_bytes() == private_path.read_bytes()
    else:
        with private_copy.open('xb') as stream: stream.write(private_path.read_bytes())
    # Check a generous neighbourhood as well as the exact candidate and parent
    # ranges, so a prior protocol's start/end allocation is not overlooked.
    starts = (args.seed_start, args.seed_start+1_000_000)
    assert args.seed_start > 1_000_000
    for old in sorted((ROOT/'benchmarks/plans').glob('*.json')):
        for value in integers(read(old)):
            assert not any(start-1000 <= value <= start+1011 for start in starts), ('Seed neighbourhood already allocated', old, value)
    arms = ['a', 'b', 'ab']; games = []
    for pair in range(12):
        order = arms[pair % 3:]+arms[:pair % 3]
        colors = ('white', 'black') if pair % 2 == 0 else ('black', 'white')
        for index, color in enumerate(colors):
            for arm in (order if index == 0 else list(reversed(order))):
                games.append(dict(arm=arm, seed=args.seed_start+pair, color=color))
    parent_build = plans[1]['parentBuild']
    common_build = plans[1]['candidateBuild']
    candidates = dict(
        a=dict(priorGamePlan=f'results/{GROWTH}/matches.json', buildRoute='growth',
            adapter='benchmarks/misty_issue_combination/adapter.py',
            matchRunner='benchmarks/misty_issue_combination/safety_match.py',
            features=dict(tacticalRefresh=False, controlledGrowth=True)),
        b=dict(priorGamePlan=f'results/{TACTICAL}/b-matches.json', buildRoute='tactical',
            adapter='benchmarks/misty_tactical_refresh/adapter.py',
            matchRunner='benchmarks/misty_tactical_refresh/game_match.py',
            features=dict(tacticalRefresh=True, controlledGrowth=False)),
        ab=dict(priorGamePlan=f'results/{TACTICAL}/ab-matches.json', buildRoute='tactical',
            adapter='benchmarks/misty_tactical_refresh/adapter.py',
            matchRunner='benchmarks/misty_tactical_refresh/game_match.py',
            features=dict(tacticalRefresh=True, controlledGrowth=True)))
    manifests = ['results/sketch5-controlled-growth-2026-11-09-v2/manifest.json',
        'results/sketch5-tactical-refresh-integration-2026-11-09-v1/manifest.json']
    extra = [str(Path(__file__).relative_to(ROOT)), *review_files.values(),
        str(private_copy.relative_to(ROOT)), private_helper, *manifests,
        'benchmarks/misty_issue_combination/cohort_study.py',
        'benchmarks/misty_issue_combination/cohort_selection.py',
        'benchmarks/misty_issue_combination/cohort_review.py',
        'benchmarks/misty_tactical_refresh/game_review.py',
        'benchmarks/misty_tactical_refresh/game_review_v3.py',
        'benchmarks/misty_tactical_refresh/decision_review.py']
    for job in (GROWTH, TACTICAL):
        extra += ['benchmarks/plans/'+job+'.json', f'results/{job}/gate.json',
            f'results/{job}/parent-runtime.json', f'results/{job}/candidate-runtime.json']
    extra += [spec['priorGamePlan'] for spec in candidates.values()]
    for path in extra:
        digest = sha(ROOT/path); assert path not in hashes or hashes[path] == digest
        hashes[path] = digest
    resources = deepcopy(plans[1]['resources']); resources['newGames'] = 72
    admission = deepcopy(plans[1]['hostAdmission']); admission['maximumTotalWaitSeconds'] = 10800
    plan = dict(id=name, status='registered', registeredAt=now.isoformat(),
        runner='benchmarks/misty_issue_combination/cohort_study.py', output='results/'+name,
        manifest=plans[1]['manifest'], afterJob=TACTICAL,
        growthSafetyReview=review_files[GROWTH], tacticalSafetyReview=review_files[TACTICAL],
        growthSafetyGate=f'results/{GROWTH}/gate.json', tacticalSafetyGate=f'results/{TACTICAL}/gate.json',
        privateSafetyReview=str(private_copy.relative_to(ROOT)), artifactManifests=manifests,
        buildRoutes=dict(parent=parent_build+'/parent', growth=parent_build+'/candidate',
            tactical=common_build+'/candidate'), candidates=candidates, arms=arms,
        hypothesis='Controlled growth100 and bounded depth4 leaf refresh may improve full-game play separately or together. Compare all three unchanged qualified candidates to the exact frozen Fogitos v4 parent before selecting one.',
        invariants='Same safety binaries, Stockfish, flag order/values, 32 roots, 8192 nodes, belief caps, five-second clock formula and commit guards. Only generated runtime-manifest paths relocate. No emergency, posterior, seed-policy or guard change.',
        screen=deepcopy(plans[1]['screen']), expectedGames=72, games=games,
        selectionTieOrder=arms, minimumScreenPoints=15,
        selectionRule='Finish all three24-game screens. Require zero forfeits on either side and clean provenance/clocks. Among arms with>=15points choose highest points then a,b,ab. Safety scores do not enter selection.',
        resources=resources, hostAdmission=admission, wallSeconds=43200,
        budgetRationale='Seventy-two sequential games at unchanged180+2. Minimum admission is72x60=4320seconds;10800seconds bounds total host waiting without changing the900-second per-gate limit or any pressure threshold. Twelve-hour totalwall ceiling; no games replaced after a stop.',
        automaticConfirmation=False, automaticPromotion=False, fiveOpponentGoalSatisfied=False,
        confirmationRule='Separate fresh100-game protocol with unchanged selected artifact/flags:>=60%points and paired95%lower bound>50%. Replication remains separate; no default promotion from this screen.',
        goalRule='At most one unchanged selected candidate receives fresh balanced24-game checks against each of frozen Linux Adaptive, native auxiliary recovery, Misty opening, Misty resolve and Misty IdleBudget; require>=18/24 each. These parent screens cannot satisfy those checks.',
        stoppingRule='Stop for review on any forfeit, host-admission, process, memory, clock, source, private-input or transaction failure. Preserve every attempt; no rerolls, seed substitutions, partial-cohort selection or gate relaxation.',
        hashes=dict(sorted(hashes.items())))
    with protocol.open('x') as stream: json.dump(plan, stream, indent=2); stream.write('\n')
    print(json.dumps(dict(protocol=str(protocol.relative_to(ROOT)), sha256=sha(protocol),
        pins=len(hashes), games=72, seedStart=args.seed_start, uploaded=False, dispatched=False)))


if __name__ == '__main__': main()
