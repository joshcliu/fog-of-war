"""Audit which escapes survived v7's final publication on recorded losing turns."""
from collections import Counter
import gzip
import json
from pathlib import Path
from statistics import mean

from benchmarks.v7_target_structure import terminal_defenses, twin_histories


def run():
    root = twin_histories.ROOT
    archive = json.loads(twin_histories.OUTPUT.read_bytes())
    geometry = json.loads(terminal_defenses.OUT.read_bytes())
    assert geometry['census'] == twin_histories.digest(twin_histories.OUTPUT)
    logs = {Path(name).parent.name: Path(name).parent for name in archive['pins']
            if name.endswith('/replay.json.gz')}
    assert len(logs) == 600
    cases = []
    for row in geometry['cases']:
        if row['source'] != 'search' or not row['escapes']:
            continue
        path = logs[row['game']] / (row['loser']+'.jsonl.gz')
        assert twin_histories.digest(root/path) == archive['pins'][str(path)]
        with gzip.open(root/path, 'rt') as handle:
            choice = json.loads(list(handle)[-1])
        assert choice['decision'] == (row['ply']+1)//2
        assert choice['choice'] == choice['move'] == row['played']
        distribution = choice['strategy']
        assert abs(sum(distribution.values())-1) < 1e-7
        assert distribution[row['played']] > 0 and row['played'] not in row['escapes']
        safe = {m:p for m,p in distribution.items() if m in row['escapes'] and p > 0}
        cases.append(dict(game=row['game'], seat=row['loser'], ply=row['ply'], chosen=row['played'],
                          published=distribution, hard=choice['pmax']>0, legal=row['legal'],
                          legalEscapes=len(row['escapes']), publishedEscapes=safe,
                          escapeMass=sum(safe.values())))
    assert len(cases) == geometry['avoidableSearch']['games']
    def summarize(rows):
        return dict(endpoints=len(rows), withEscape=sum(bool(x['publishedEscapes']) for x in rows),
                    hardCommit=sum(x['hard'] for x in rows),
                    singleton=sum(len(x['published'])==1 for x in rows),
                    meanEscapeMass=mean(x['escapeMass'] for x in rows))
    result = dict(summary=summarize(cases), bySeat={s:summarize([x for x in cases if x['seat']==s])
                  for s in ('white','black')}, sizes=Counter(len(x['published']) for x in cases),
                  cases=cases, classification=twin_histories.digest(terminal_defenses.OUT),
                  code=twin_histories.digest(Path(__file__)),
                  interpretation='Selected realized losses on which a legal choice would avoid immediate king capture on the real board. The final distribution was logged live. Neither the unpurified strategy nor all searched boards are available in these rows. The defender may have been unable to identify an escape privately. Surviving one move does not imply saving the game.')
    twin_histories.write(root/'results/local-v7-terminal-published-escapes-2026-11-27.json',result)
    print(json.dumps(result['summary']))


if __name__ == '__main__':
    run()
