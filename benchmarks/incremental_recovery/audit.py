from run_support_recovery_study import audit_support


def audit_incremental(data):
    result = audit_support(data)
    for game in data['games']:
        previous = {k: 0 for k in ('incrementalRecoveryCalls', 'incrementalRecoveryResumes',
                    'incrementalRecoveryResumedSuccesses', 'incrementalRecoveryChildren')}
        for m in game['metrics']:
            if m.get('incrementalRecovery') is not True:
                raise ValueError('Missing incremental recovery flag')
            if m['incrementalRecoveryInvariantFailures'] != 0:
                raise ValueError('Recovery integrity failure')
            if m['incrementalRecoveryRetiredNodes'] > 1000000:
                raise ValueError('Retired recovery exceeds bounded storage')
            if m['incrementalRecoveryEpisodeCalls'] > 8:
                raise ValueError('Recovery exceeded eight-call episode limit')
            if m['beliefReady'] and m['incrementalRecoveryActive']:
                raise ValueError('Current belief still has an active recovery trial')
            if m['supportCheckpointStates'] > 2000000:
                raise ValueError('Too many checkpoint states')
            for key, value in previous.items():
                if m[key] < value:
                    raise ValueError('Recovery cumulative metric moved backwards: ' + key)
                previous[key] = m[key]
            if m['incrementalRecoveryResumedSuccesses'] > m['supportRecoverySuccesses']:
                raise ValueError('Resumed successes exceed all successes')
    return result


def diagnostic_passed(cases, expected=4):
    if len(cases) != expected or not all(c['clean'] for c in cases):
        return False
    restarted = sum(c['variants']['restart']['recoveries'] > 0 for c in cases)
    incremental = sum(c['variants']['incremental']['recoveries'] > 0 for c in cases)
    resumed = sum(c['variants']['incremental']['resumedSuccesses'] > 0 for c in cases)
    return resumed >= 1 and incremental > restarted
