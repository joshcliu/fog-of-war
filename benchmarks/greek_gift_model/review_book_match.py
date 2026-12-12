"""Audit closed games, then measure where the deeper policy has advice on their actual paths."""
from collections import Counter, defaultdict
import gzip
import json
import sqlite3
import sys

from benchmarks.greek_gift_model import build_expanded_book as b
from benchmarks.greek_gift_model import expanded_book as book
from benchmarks.greek_gift_model.both_color_book import is_capture_or_promotion

ID='sketch5-v7-connected-book-200-2026-11-22-v1'
STUDY=b.ROOT/'results'/ID


def collect():
    roster=b.read(STUDY/'match-roster.json')
    closed=[json.loads(l) for l in (STUDY/'match-closed.jsonl').read_text().splitlines()]
    assert all(r['ok'] for r in closed)
    rows=[x['row'] for x in closed]
    assert len(rows)==len({r['id'] for r in rows}) and {r['id'] for r in rows}<={x['id'] for x in roster}
    model=b.read(b.OUT/'priors.json')
    db=sqlite3.connect((b.OUT/'shallow.sqlite').resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
    buckets=defaultdict(Counter)
    lines=defaultdict(Counter)
    initial=defaultdict(Counter)
    repertoire=defaultdict(Counter)
    n_changed=0
    for r in rows:
        p=STUDY/'match'/r['id']
        with gzip.open(p/'replay.json.gz','rt') as f:game=json.load(f)
        point=.5 if game['result']=='1/2-1/2' else float(game['result']==('1-0' if r['color']=='white' else '0-1'))
        assert point==r['points']
        n_changed+=bool(r['changes'])
        for o in r['opening'][:2]:
            repertoire[f"{r['color']} {o['turn']} {o['played']}"].update(games=1,points=point)
        changes=[o for o in r['opening'] if o['played']!=o['native']]
        first=changes[0] if changes else None
        if first:
            label=f"{r['color']} {first['turn']} {first['native']} to {first['played']}"
        else:
            label=r['color']+' no switch'
        initial[label].update(games=1,points=point)
        for o in changes:
            label=f"{r['color']} {o['turn']} {o['native']} to {o['played']}"
            lines[label].update(games=1,points=point)
        for side in b.SIDES:
            actor='book' if side==r['color'] else 'v7'
            with gzip.open(p/(side+'.jsonl.gz'),'rt') as f:trace=[json.loads(line) for line in f]
            for (turn,key,feat,actual,views),row in zip(b.decisions(game,side),trace):
                assert actual==row['move']
                c=buckets[f'{actor}/{side}/{1+4*((turn-1)//4)}-{4+4*((turn-1)//4)}']
                c['decisions']+=1
                if turn<=3:
                    val=db.execute('SELECT tier,moves FROM openings WHERE key=?',(bytes.fromhex(key),)).fetchone()
                    assert val
                    tier,weights=val[0],json.loads(val[1])
                else:
                    tier,weights=book.advice(model,side,turn,key,feat)
                assert set(weights)<=set(feat['legal'])
                specific=not(tier.endswith('-turn') or tier=='legal')
                c['exact']+=tier in ('original','greek-history','field-history')
                c['hasSpecificProposal']+=specific
                source=row['decisionSource']
                native=row.get('bookNative',actual)
                eligible=(turn<=3 or specific) and source=='search' and not is_capture_or_promotion(views[-1],native)
                c['tacticOrIncomplete']+=source!='search' or is_capture_or_promotion(views[-1],native)
                c['canOverride']+=eligible
                if eligible:
                    total=sum(weights.values())
                    c['sumSwitchProbability']+=1.0-weights.get(native,0)/total
    db.close()
    def compact(counts):
        return dict(sorted(counts.items(),key=lambda item:(-item[1]['games'],item[0]))[:12])
    return dict(games=len(rows),changedGames=n_changed,changes=sum(r['changes'] for r in rows),
                firstSwitch=compact(initial),switches=compact(lines),playedFirstAndSecond=dict(repertoire),shadow=buckets,
                scope='Observation and own accepted action only. Shadow follows both recorded paths. Switch probabilities and terminal scores by opening are descriptive.')


if __name__=='__main__':
    report=collect()
    if len(sys.argv)>1 and sys.argv[1]=='--final':
        assert report['games']==200 and b.read(STUDY/'result.json')['games']==200
        b.dump(STUDY/'opening-review.json',report)
    print(json.dumps({k:v for k,v in report.items() if k!='shadow'},indent=2))
