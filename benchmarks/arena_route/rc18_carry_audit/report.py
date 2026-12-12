"""Report target positions once per enrolled history, with preparation and coverage counts."""
import json
import sys
from collections import Counter
from pathlib import Path
from statistics import median


def summarize(cases):
    counts=Counter()
    prior_work=[]
    historical_work=[]
    discarded_counts=[]
    historical_drops=[]
    case_rows=[]
    for case in cases:
        prior,target=case['turns'][-2:]
        counts['cases']+=1
        counts['preparedCases']+=bool(prior.get('auditPrepared'))
        counts['targetSearches']+='auditSelected' in target
        counts['historicalCapCases']+=case['originalDropped']>0
        counts['replayedCapCases']+=target.get('droppedOnPath',0)>0
        counts['rebuildCases']+=target.get('auditFreshExpanded',0)>0
        if target.get('auditLastExpandedLost',0)!=target.get('auditFreshExpanded',0)+target.get('auditRetainedLeaf',0):
            raise ValueError('inconsistent last-copy count')
        counts.update({k:v for k,v in target.items() if k.startswith('audit') and type(v) is int})
        prior_work.append(prior.get('expansions',0));historical_work.append(case['originalPriorExpansions'])
        discarded_counts.append(target.get('droppedOnPath',0));historical_drops.append(case['originalDropped'])
        case_rows.append({**{k:case[k] for k in ('id','seq','originalDropped')},
                          'replayedDrop':discarded_counts[-1],
                          'selectedExpandedBefore':target.get('auditExpandedBefore',0),
                          'rebuiltFresh':target.get('auditFreshExpanded',0),
                          'expandedNodes':target.get('auditRichExpanded',0),
                          'materializedNodes':target.get('auditRichNodes',0)})
    before=counts['auditExpandedBefore']
    return dict(counts=counts,
                selectedExpandedRebuiltFraction=counts['auditFreshExpanded']/before if before else None,
                medianPreviousExpansions=dict(historical=median(historical_work),replayed=median(prior_work)),
                medianCapDiscard=dict(historical=median(historical_drops),replayed=median(discarded_counts)),
                byCase=case_rows)


if __name__=='__main__':
    directory=Path(sys.argv[1])
    cases=[json.loads(p.read_text()) for p in sorted(directory.glob('stock-*.json'))]
    if len(cases)!=24 or not (directory/'complete.json').exists():
        raise RuntimeError('Study incomplete')
    panel={s:summarize([c for c in cases if c['stratum']==s]) for s in ('pressure','representative')}
    c=panel['pressure']['counts']
    panel['qualifiedForControlledExperiment']=(c['replayedCapCases']>=4 and c['rebuildCases']>=4 and
                                              panel['pressure']['selectedExpandedRebuiltFraction']>=.02)
    print(json.dumps(panel,indent=2))
