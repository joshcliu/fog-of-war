"""Summarize actual cache activations separately from the preregistered timing decision."""
import json
from pathlib import Path
from statistics import median
import sys

def summarize(folder):
    terminal = folder / 'decision.json'
    error = folder / 'error.json'
    groups = {}
    for file in sorted(folder.glob('stock-*-0.json')):
        row = json.loads(file.read_text())
        off, on = (row['arms'][arm] for arm in ('off', 'on'))
        if off['evidence'] != on['evidence']:
            continue
        bank_off = [turn['bank'] for turn in off['clocks']]
        bank_on = [turn['bank'] for turn in on['clocks']]
        if bank_off != bank_on:
            raise ValueError(f'Bank mismatch on {file.name}')
        groups.setdefault(row['stratum'], []).append((off, on))
    result = {}
    for name, examples in groups.items():
        prepares = [on['activity'][0] for off,on in examples]
        targets = [on['activity'][1] for off,on in examples]
        result[name] = dict(
            exactCases=len(examples),
            casesWithReuse=sum(x['transitionHits'] > 0 for x in targets),
            reusedRoots=sum(x['transitionHits'] for x in targets),
            reusedEdges=sum(x['transitionReusedEdges'] for x in targets),
            capturedParentStates=sum(x['transitionStored'] for x in prepares),
            overflowAttempts=sum(x['transitionOverflow'] for x in prepares),
            medianPriorExpansions=median(on['evidence'][-2]['expansions'] for off,on in examples),
            medianTargetExpansions=median(on['evidence'][-1]['expansions'] for off,on in examples),
            maxPeakRSSKiB=max(on['childPeakKiB'] for off,on in examples),
        )
    final = None
    if terminal.exists():
        x = json.loads(terminal.read_text())
        final = {k:v for k,v in x.items() if k != 'panel'}
        if 'panel' in x:
            final['timing'] = {name:{k:v for k,v in row.items() if k!='cases'}
                               for name,row in x['panel'].items()}
    return dict(semantic=result, error=json.loads(error.read_text()) if error.exists() else None,
                decision=final)

if __name__ == '__main__':
    print(json.dumps(summarize(Path(sys.argv[1])), indent=2))
