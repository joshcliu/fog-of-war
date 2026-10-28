from aux_recovery.audit import audit_metrics as recovery_audit, work_summary as recovery_work

def audit_metrics(metrics):
    recovery_audit(metrics)
    for m in metrics:
        if not m.get('anytimeEnabled'):
            raise ValueError('Anytime flag missing')
        if not m['fallback']:
            if m['anytimePolicyStage'] not in ('root-evaluation','solver') or m['anytimePolicyRoots']<1:
                raise ValueError('Searched decision has no complete current policy')
            if m['anytimeRescued'] and m['searchReuseValid']:
                raise ValueError('Interrupted tree allowed reuse')
            if m['anytimePolicyStage']=='root-evaluation' and m['anytimePolicyIterations']:
                raise ValueError('Provisional policy mislabeled as a solver iteration')
            if abs(sum(m['strategy'].values())-1)>1e-8 or m['move'] not in m['strategy']:
                raise ValueError('Returned action outside completed policy')

def work_summary(games):
    result=recovery_work(games);ms=[m for g in games for m in g['metrics']]
    result.update(anytimeRescues=sum(bool(m.get('anytimeRescued')) for m in ms),
        provisionalRootPolicies=sum(m.get('anytimePolicyStage')=='root-evaluation' for m in ms),
        fullSolverPolicies=sum(m.get('anytimePolicyStage')=='solver' for m in ms),
        maxDeferredCleanupSeconds=max((m.get('deferredCleanupSeconds',0) for m in ms),default=0))
    return result
