"""Saved-data checks independent of the candidate selection implementation."""
import math
from benchmarks.misty_soft_selection.guard_contract import audit_row


def audit_decision(row):
    audit_row(row)
    if row['source']=='emergency':
        return False
    g=row['kingGuard'];note=g.get('royalPriority')
    assert row.get('royalPriorityEnabled') and note, 'Missing enabled final guard'
    assert note['output']==row['move'] and note['threshold']==[1,20]
    counts,values,n=g['counts'],g['values'],g['worlds'];key=note['input']
    risk=counts.get(key)
    qualified=(n>0 and risk is not None and risk[0]==n and 0<=risk[1]<=n
               and key in values and math.isfinite(values[key]) and risk[1]*20>=n)
    safe=[m for m,c in counts.items() if c==[n,0] and m in values and math.isfinite(values[m])]
    expected=sorted(safe,key=lambda m:(-values[m],m))[0] if qualified and safe else key
    assert expected==row['move'],'Final action does not follow registered rule'
    assert note['changed']==(expected!=key)
    return note['changed']
