"""Read-only final ledger audit for the user-shortened confirmation."""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'results/sketch5-misty-confirmation-segment2-2026-11-02-v1'
REVIEW = ROOT / 'results/misty-confirmation-continuation-review-2026-11-02'


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_text())


def main():
    target = REVIEW / 'user-shortened-final-audit.json'
    assert not target.exists()
    plan = read(ROOT / 'benchmarks/plans/sketch5-misty-confirmation-segment2-2026-11-02-v1.json')
    inherited = {**plan['inheritedFilesSha256'], **plan['previousFilesSha256']}
    for path, digest in inherited.items():
        assert sha(ROOT / path) == digest, path
    current = read(OUT / 'confirmation-summary.json')
    previous = read(ROOT / plan['previousOutput'] / 'confirmation-summary.json')
    games = current['games']
    schedule = [(seed, color) for seed in range(1592101, 1592151) for color in ('black', 'white')]
    assert [(g['seed'], g['color']) for g in games] == schedule[:21]
    for a, b in zip(games[:14], previous['games']):
        for key in ('seed', 'color', 'score', 'result', 'reason', 'failure', 'plies', 'seconds', 'metrics'):
            assert a[key] == b[key]
    assert len(current['audits']) == len(games) == 21
    assert not any(g['failure'] for g in games)
    for a in current['audits']:
        assert not any(a[k] for k in ('candidateForfeits', 'opponentForfeits', 'clockAnomalies', 'overshoots', 'memoryViolations', 'missingMetrics'))
    progress = read(OUT / 'progress.json')
    attempts = progress['attempts']
    assert len(attempts) == 29 and all(a['status'] == 'completed' and a['returncode'] == 0 for a in attempts)
    assert [(a['seed'], a['color']) for a in attempts if a['stage'] == 'confirmation'] == schedule[:21]
    assert not progress['activeGame'] and progress['pendingGame']['seed'] == 1592111
    assert progress['pendingGame']['color'] == 'white' and progress['error'] == 'KeyboardInterrupt()'
    assert progress['failedLaunchOrGameAttempts'] == 0
    assert sorted(p.name for p in (OUT / 'matches').iterdir()) == sorted(f'confirmation-{s}-{c}' for s,c in schedule[14:21])
    job = ROOT / 'results/remote-jobs' / plan['id']
    state, stop = read(job / 'state.json'), read(job / 'user-stop-after-20.json')
    assert state['status'] == 'failed' and state['exitCode'] == -2
    assert stop['initialProgress']['stages']['confirmation']['games'] == 20
    assert stop['initialProgress']['activeGame']['seed'] == 1592111
    assert stop['boundaryProgress']['stages']['confirmation']['games'] == 21
    assert not stop['boundaryProgress']['activeGame']
    status = read(REVIEW / 'user-stop-terminal-status.json')
    remote = next(j for j in status['jobs'] if j['id'] == plan['id'])
    assert not remote['processPresent'] and remote['exitCode'] == -2
    window = read(REVIEW / 'segment2-all7-user-stop-v2.json')
    assert window['passed'] and window['closedGamesAudited'] == 7 and window['verifiedBookMoves'] == 1
    snapshot = ROOT / window['snapshot']
    snapshot_manifest = read(snapshot / 'manifest.json')
    for path, digest in snapshot_manifest['sha256'].items():
        assert sha(snapshot / path) == digest
        if path.startswith('matches/'):
            assert sha(OUT / path) == digest
    terminal = read(REVIEW / 'terminal-audit-v1.json')
    assert terminal['passed'] and terminal['totalConfirmationGames'] == 14
    prefix = games[:20]
    assert sum(g['score'] for g in prefix) == 16
    assert sum(g['score'] for g in games) == 16.5
    assert sum(r['source'] == 'emergency' for g in games for r in g['metrics']) == 0
    evidence = list(OUT.rglob('*')) + [job/'state.json', job/'user-stop-after-20.json',
        REVIEW/'user-stop-terminal-status.json', REVIEW/'segment2-all7-user-stop-v2.json',
        REVIEW/'segment2-all7-user-stop.json', REVIEW/'terminal-audit-v1.json', Path(__file__)]
    report = dict(passed=True, userStopped=True, createdAt=datetime.now(timezone.utc).isoformat(),
        games=21, points=16.5, wins=15, draws=3, losses=3, forfeits=0, emergencyDecisions=0,
        requestedPrefix=dict(games=20, points=16, wins=15, draws=2, losses=3, balancedPairs=10),
        overflow=dict(seed=1592111, color='black', score=.5, reason='Already underway at user request'),
        terminalReason='User stop at inactive game boundary; SIGINT is administrative, not a game failure',
        confirmationPassed=False, defaultChanged=False, runtimeRehashRequiredRemotely=True,
        auditCorrection='Pinned opening-book pre-search decision verified from private observation; original failed audit retained',
        inferenceLimit='Shortened after outcomes visible. Descriptive score, not completed preregistered 100-game confirmation.',
        inheritedFilesVerified=len(inherited), hashes={str(p.relative_to(ROOT)):sha(p) for p in evidence if p.is_file()})
    with target.open('x') as handle:
        json.dump(report, handle, indent=2)
        handle.write('\n')
    print(json.dumps({k:v for k,v in report.items() if k != 'hashes'}, indent=2))


if __name__ == '__main__':
    main()
