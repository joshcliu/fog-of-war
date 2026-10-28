from clock_breadth.audit import audit_metrics as breadth_audit, work_summary as breadth_work

def audit_metrics(metrics):
    breadth_audit(metrics)
    for m in metrics:
        if not m.get('auxRecoveryEnabled') or m['auxRecoveryIntegrityErrors']:
            raise ValueError('Recovery flag/integrity error')
        if m['auxRecoveryAllowanceSeconds']>min(.10,.05*m['turnBudget'])+1e-6:
            raise ValueError('Recovery allowance policy mismatch')
        if m['auxRecoveryEligible'] and (m['auxRecoverySeconds']>m['auxRecoveryAllowanceSeconds']+.005 or m['auxRecoveryOverrunSeconds']>.005):
            raise ValueError('Recovery deadline violation')
        if m['auxRecoveryCommitted'] and (not m['auxCurrentEndpoint'] or not m['modelValid'] or
                not m['mainDepletedBeforeAuxRecovery'] or not 0<m['auxRecoveryStates']<=4096 or m['depleted']):
            raise ValueError('Invalid recovery commit')

def work_summary(games):
    result=breadth_work(games);ms=[m for g in games for m in g['metrics']]
    result.update(auxRecoveryCommits=sum(bool(m['auxRecoveryCommitted']) for m in ms),
        auxRecoveryAttempts=sum(bool(m['auxRecoveryAttempted']) for m in ms),
        recoveredSearchDecisions=sum(m['auxRecoveryCommitted'] and not m['fallback'] for m in ms),
        maxAuxRecoverySeconds=max((m['auxRecoverySeconds'] for m in ms),default=0))
    return result
