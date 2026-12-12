"""Compile the both-color private repertoire and verify it against independent rules."""
import argparse
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import gzip
import json
import os
import random
import shutil
import sqlite3
import subprocess
import sys

from benchmarks.compute_slot import ROOT, compute_slot
from benchmarks.greek_gift_model import expanded_book as book
from benchmarks.greek_gift_model import connected_book_study as pilot
from benchmarks.v7_opening_tables import verify
from uniform_random import ObservationTracker, infer_en_passant
import chess

HERE = Path(__file__).resolve().parent
PLAN = json.loads((HERE/'expanded_book_protocol.json').read_bytes())
OUT = ROOT/'results'/PLAN['id']
TMP = ROOT/'.build'/PLAN['id']
OLD = ROOT/PLAN['original']
DATA = ROOT/PLAN['archive']
BASE = 'sketch5-v7-opening-table-census-2026-11-22-v1'
SIDES = ('white','black')
read = pilot.read


def dump(path, obj):
    tmp = path.with_suffix(path.suffix+'.tmp')
    tmp.write_text(json.dumps(obj, sort_keys=True, separators=(',', ':'))+'\n')
    tmp.replace(path)


def write_census():
    plan = read(ROOT/'benchmarks/plans'/f'{BASE}.json')
    src = ROOT/'benchmarks/v7_opening_tables/census.cpp'
    belief = ROOT/plan['native']
    for file in (src,belief):
        assert pilot.hash_file(file) == plan['hashes'][str(file.relative_to(ROOT))]
    shutil.copyfile(belief,TMP/'belief.cpp')
    header, marker, _ = src.read_text().partition('int main(int argc,char** argv)')
    assert marker
    (TMP/'opening_census.hpp').write_text(header)
    binary = TMP/'private-book-census'
    subprocess.run(['c++','-O3','-std=c++17','-I',str(TMP),str(HERE/'private_book_census.cpp'),'-lz','-o',str(binary)], check=True)
    for depth in range(6):
        path=TMP/f'ply-{depth}.tsv.gz'
        if not path.exists():
            tmp=path.with_suffix('.new')
            subprocess.run([str(binary),str(depth),str(tmp)],check=True)
            tmp.replace(path)
        print('enumerated',depth,flush=True)


def archive(groups):
    assert pilot.hash_file(DATA/'manifest.json') == PLAN['manifestSha256']
    files={r['id']:r for r in read(DATA/'manifest.json')['games']}
    for row in read(DATA/'selection.json'):
        greek = 'white' if row['white']=='Greek Gift' else 'black'
        if row[greek+'Version'] not in groups:
            continue
        f=files[row['id']]
        raw=(ROOT/f['path']).read_bytes()
        assert sha256(raw).hexdigest()==f['sha256']
        g=json.loads(raw)
        assert g['id']==row['id'] and g[greek]=='Greek Gift' and g[greek+'Version']==row[greek+'Version']
        yield greek,g


def decisions(game,side):
    history=book.OpeningBook({},side,0)
    stream=book.Stream(side)
    frames=game['frames']
    for ply in range(int(side=='black'), min(len(frames)-1,2*PLAN['depth']), 2):
        views=[f[side] for f in frames[max(0,ply-1):ply+1]]
        key=history.observe(views)
        for v in views:
            f=stream.observe(v,180.)
        move=frames[ply+1]['move']
        assert move in f['legal']
        yield history.turn,key,f,move,views
        history.commit(move)
        stream.record(move)


def fit():
    assert pilot.hash_file(OLD/'book.json')==PLAN['originalTableSha256']
    model={'original':{k:v['moves'] for k,v in read(OLD/'book.json').items()}}
    tallies={f'{who}-{tier}':defaultdict(dict) for who in ('greek','field') for tier in ('history','view','formation','turn')}
    teams={}
    stats=Counter()
    for greek,g in archive({25,27,28,29}):
        stats['games']+=1
        other='black' if greek=='white' else 'white'
        team=g[other+'PlayerId']
        mask=1 << teams.setdefault(team,len(teams))
        for side in SIDES:
            who='greek' if side==greek else 'field'
            for turn,key,f,move,_ in decisions(g,side):
                stats[who+'Decisions']+=1
                for tier,k in (('history',key),('view',book.view_key(side,turn,f)),('formation',book.formation_key(side,turn,f['view'])),('turn',f'{side}/{turn}')):
                    entry=tallies[who+'-'+tier][k].setdefault(move,[0,0])
                    entry[0]+=1
                    entry[1]|=mask
    for tier,counts in tallies.items():
        model[tier]={}
        for key,actions in counts.items():
            total=sum(pair[0] for pair in actions.values())
            if total<5: continue
            kept={m:n for m,(n,mask) in actions.items() if n>=3 and 10*n>=total and mask.bit_count()>=2}
            if kept: model[tier][key]=kept
    assert stats['games']==4988
    dump(OUT/'priors.json',model)
    dump(OUT/'training.json',dict(counts=stats,teams=len(teams),keys={k:len(v) for k,v in model.items()}))
    print('trained',stats,flush=True)


def records(depth):
    with gzip.open(TMP/f'ply-{depth}.tsv.gz','rt') as f:
        for line in f:
            events,marked,worlds=line.rstrip().split('\t')
            words=marked.split()
            actions={x[:-1] for x in words}
            assert len(words)==len(actions)
            yield tuple(events.split()),actions,{x[:-1] for x in words if x[-1]=='!'},int(worlds)


def features(side,events,legal):
    white=side=='white'
    tracker=ObservationTracker(white)
    for e in events:
        if len(e)==64:
            tracker.observe(e)
        else:
            tracker.record_move(chess.Move.from_uci(e))
    return dict(view=tracker.current,rights=tracker.rights,ep=infer_en_passant(tracker.previous,tracker.current,white),legal=legal)


def materialize():
    model=read(OUT/'priors.json')
    tmp=TMP/'shallow-build.sqlite'
    if tmp.exists(): tmp.unlink()
    db=sqlite3.connect(tmp)
    db.execute('CREATE TABLE openings (key BLOB PRIMARY KEY, tier TEXT NOT NULL, moves TEXT NOT NULL) WITHOUT ROWID')
    layers=[]
    for d in range(6):
        side=SIDES[d%2]
        level=Counter()
        tiers=Counter()
        for events,legal,bad,n in records(d):
            key=book.event_key(side,events)
            f=features(side,events,legal)
            tier,moves=book.advice(model,side,1+d//2,key,f,bad)
            assert moves and moves.keys()<=legal and (bad==legal or moves.keys().isdisjoint(bad))
            db.execute('INSERT INTO openings VALUES (?,?,?)',(bytes.fromhex(key),tier,json.dumps(moves,separators=(',',':'),sort_keys=True)))
            level['entries']+=1
            level['memberships']+=n
            level['historiesWithCertainLoss']+=bool(bad)
            level['allMovesLose']+=bad==legal
            tiers[tier]+=1
        expected=read(ROOT/'results'/BASE/f'ply-{d}.json')
        assert all(level[k]==expected[k] for k in ('entries','memberships')), (d,level,expected)
        layers.append(dict(ply=d,side=side,counts=level,tiers=tiers))
        db.commit()
        print('stored',d,level,flush=True)
    assert db.execute('pragma integrity_check').fetchone()==('ok',)
    db.close()
    tmp.replace(OUT/'shallow.sqlite')
    dump(OUT/'layers.json',layers)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('stage',choices=['census','fit','table','verify','play','all'])
    args=parser.parse_args()
    OUT.mkdir(exist_ok=True)
    TMP.mkdir(parents=True,exist_ok=True)
    with compute_slot('Expanded v7 private opening repertoire '+args.stage):
        for stage,func in [('census',write_census),('fit',fit),('table',materialize)]:
            if args.stage in (stage,'all'):
                func()
        if args.stage in ('verify','play','all'):
            from benchmarks.greek_gift_model import verify_expanded_book as audit
            if args.stage in ('verify','all'): audit.verify_all()
            if args.stage in ('play','all'): audit.playing_smoke()


if __name__=='__main__':
    main()
