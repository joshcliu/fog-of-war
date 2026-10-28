def audit_capture(data):
    result={'decisions':0,'inferredDecisions':0,'appliedDecisions':0,'changedDecisions':0}
    for game in data['games']:
        count=0
        for m in game['metrics']:
            if m.get('captureHistory') is not True:raise ValueError('Missing capture-history flag')
            if m['captureHistoryInferences']<count:raise ValueError('Inference counter moved backwards')
            count=m['captureHistoryInferences']
            inferred=m['captureHistoryInferred'];applied=m['captureHistoryApplied'];changed=m['captureHistoryChanged']
            if inferred:
                if m['captureHistoryKind'] not in (3,4) or not(0<=m['captureHistorySource']<64 and 0<=m['captureHistoryTarget']<64):raise ValueError('Invalid inferred piece')
            elif (m['captureHistorySource'],m['captureHistoryTarget'],m['captureHistoryKind'])!=(-1,-1,-1):raise ValueError('Stale inference')
            if applied!=(inferred and m['fallback']) or changed and not applied:raise ValueError('Guard escaped fallback-only scope')
            result['decisions']+=1;result['inferredDecisions']+=inferred;result['appliedDecisions']+=applied;result['changedDecisions']+=changed
    return result

def diagnostic_passed(report):
    return report['complete'] and report['inferredHeldout']>=1 and report['falseInferences']==0 and report['legalMismatches']==0 and report['missedSafeActions']==0 and report['developmentLocationPassed']
