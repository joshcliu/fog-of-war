import json
from pathlib import Path
from statistics import median
import sys
d=Path(sys.argv[1])
if not (d/'complete.json').is_file():raise ValueError('study incomplete')
cases=[json.loads(p.read_text()) for p in sorted(d.glob('stock-*.json')) if not p.name.endswith('.child.json')]
if len(cases)!=16:raise ValueError('missing case')
rows={}
for color in ('white','black'):
    group=[c for c in cases if c['color']==color]; seen=[c for c in group if 'changed' in c]
    rows[color]=dict(enrolled=len(group),captured=len(seen),affected=sum(c['priorTV']>1e-10 for c in seen),
                     changed=sum(c['changed'] for c in seen),medianPriorTV=median(c['priorTV'] for c in seen) if seen else None,
                     maxCounterfactualError=max((c['matchError'] for c in seen),default=None))
passed=all(r['affected']>0 for r in rows.values()) and sum(r['changed'] for r in rows.values())>=2
print(json.dumps(dict(colors=rows,eligibleForFurtherEvaluation=passed,changedCases=[
    [c['id'],c['seq'],c['stock']['choice'],c['candidate']['choice'],c['priorTV']] for c in cases if c.get('changed')]),indent=2))
