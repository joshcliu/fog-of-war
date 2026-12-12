"""Inspect the expanded repertoire at one decision using only that seat's private wire."""
import argparse
import gzip
import json
from pathlib import Path
import sqlite3

from benchmarks.greek_gift_model.expanded_book import OpeningBook, Stream, advice

ROOT=Path(__file__).resolve().parents[2]
DEFAULT=ROOT/'results/local-v7-expanded-private-book-2026-11-22-v1'


def inspect(frames,side,turn,folder,fourth_table=None):
    ply=2*(turn-1)+int(side=='black')
    if not 1<=turn<=12 or ply>=len(frames)-1:raise ValueError('Select a played own decision between 1 and 12')
    prefix=OpeningBook({},side,0)
    stream=Stream(side)
    for i in range(int(side=='black'),ply+1,2):
        views=[f[side] for f in frames[max(0,i-1):i+1]]
        key=prefix.observe(views)
        for view in views: f=stream.observe(view,180.)
        if i<ply:
            mine=frames[i+1]['move']
            prefix.commit(mine)
            stream.record(mine)
    fourth=None
    if turn==4 and fourth_table is not None:
        pages=sqlite3.connect(fourth_table.resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
        try:
            fourth=pages.execute('SELECT tier,moves,worlds,certainLoss FROM fourth WHERE key=? AND side=?',
                                 (bytes.fromhex(key),side)).fetchone()
        finally:pages.close()
    if fourth:
        tier,weights=fourth[0],json.loads(fourth[1])
    elif turn<=3:
        db=sqlite3.connect((folder/'shallow.sqlite').resolve().as_uri()+'?mode=ro&immutable=1',uri=True)
        try:
            row=db.execute('SELECT tier,moves FROM openings WHERE key=?',(bytes.fromhex(key),)).fetchone()
        finally: db.close()
        if not row:raise ValueError('Unknown early private history')
        tier,weights=row[0],json.loads(row[1])
    else:
        model=json.loads((folder/'priors.json').read_bytes())
        tier,weights=advice(model,side,turn,key,f)
    assert set(weights)<=set(f['legal'])
    total=sum(weights.values())
    return dict(side=side,ownTurn=turn,key=key,view=f['view'],legal=len(f['legal']),tier=tier,
                exactFourthPage=None if fourth is None else dict(compatibleBoards=fourth[2],alwaysLose=json.loads(fourth[3])),
                canOverrideQuietNative=turn<=3 or (tier!='legal' and not tier.endswith('-turn')),
                proposals=[dict(move=m,weight=n,probability=n/total) for m,n in sorted(weights.items(),key=lambda i:(-i[1],i[0]))])


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('replay',type=Path)
    p.add_argument('side',choices=['white','black'])
    p.add_argument('turn',type=int,help='Own move number, from 1 to 12')
    p.add_argument('--book',type=Path,default=DEFAULT)
    p.add_argument('--fourth-table',type=Path,help='Optional supplemental fourth-decision SQLite table')
    a=p.parse_args()
    with (gzip.open(a.replay,'rt') if a.replay.suffix=='.gz' else a.replay.open()) as f:
        g=json.load(f)
    print(json.dumps(inspect(g['frames'],a.side,a.turn,a.book,a.fourth_table),indent=2))
