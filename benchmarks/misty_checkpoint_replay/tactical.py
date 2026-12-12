"""Offline, opt-in policy prototype for a small recovered support.

This is a conservative preference over an approximate set, NOT a confidence
interval or a guarantee about reality. It is deliberately not installed in any
playing controller or queued Linux study.
"""
import math


def choose(original, *, counts, values, support_worlds, scan_complete,
           support_complete, certified_subset, endpoint, scan_endpoint,
           digest, scan_digest, visible_royal_capture=False, value_band=.2):
    if endpoint != scan_endpoint or digest != scan_digest:
        raise ValueError('Stale recovery risk scan')
    if visible_royal_capture:
        return original, 'visible royal capture'
    if not (certified_subset and support_complete and scan_complete and 0 < support_worlds <= 64):
        return original, 'requires a fully scanned small certified subset'
    if original not in values or not math.isfinite(values[original]):
        return original, 'missing chosen value'
    if counts.get(original, [0])[0] != support_worlds:
        return original, 'chosen action lacks complete support'
    if counts[original][1] == 0:
        return original, 'no immediate loss found for chosen action'
    eligible=[move for move,pair in counts.items() if pair == [support_worlds,0]
              and move in values and math.isfinite(values[move])
              and values[original]-values[move] <= value_band]
    if not eligible:
        return original, 'no value-comparable zero-loss alternative'
    return min(eligible,key=lambda move:(-values[move],move)), 'conservative safety within recovered subset'


def main():
    import hashlib,json
    from pathlib import Path
    root=Path(__file__).resolve().parents[2]
    plan=json.loads((root/'benchmarks/plans/macos-misty-recovery-tactical-replay-2026-11-03-v1.json').read_text())
    for path,digest in plan['hashes'].items():
        assert hashlib.sha256((root/path).read_bytes()).hexdigest()==digest
    out=root/plan['output'];out.mkdir(parents=True,exist_ok=False)
    data=json.loads((root/plan['input']).read_text())
    rows=[]
    for case in data['cases']:
        d=case['decision'];g=d['kingGuard']
        args=dict(counts=g['counts'],values=g['values'],support_worlds=d['currentWorlds'],
            scan_complete=g['completed'],support_complete=d['enumerationComplete'],
            certified_subset=case['recoveredRootsAreSampleNotPosterior'],endpoint=d['endpoint'],
            scan_endpoint=g['endpoint'],digest=d['digest'],scan_digest=g['digest'])
        move,reason=choose(d['move'],**args)
        assert move in g['counts']
        assert choose(d['move'],**dict(args,certified_subset=False))[0]==d['move']
        assert choose(d['move'],**dict(args,support_complete=False))[0]==d['move']
        assert choose(d['move'],**args,visible_royal_capture=True)[0]==d['move']
        try:choose(d['move'],**dict(args,scan_digest='stale'))
        except ValueError:pass
        else:raise AssertionError('stale scan accepted')
        rows.append(dict(case=case['case']['id'],input=d['move'],output=move,reason=reason,
            before=g['counts'][d['move']],after=g['counts'][move],
            valueBefore=g['values'][d['move']],valueAfter=g['values'][move]))
    assert sum(r['input']!=r['output'] for r in rows)==1
    assert rows[-1]['output']=='d6d5'
    result=dict(passed=True,rows=rows,checks='stale scans, uncertified/incomplete subsets and visible royal captures',
        scope='Known-example development replay only; no independent validation or new search.',
        strengthEvidence=False,controllerInstalled=False)
    (out/'protocol.json').write_text(json.dumps(plan,indent=2)+'\n')
    (out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
