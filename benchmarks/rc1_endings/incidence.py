"""Enumerate only decisions with material known from Fogitos's complete private history."""
from collections import Counter, defaultdict
import gzip
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.reply_order.bare_king_incidence import count_game
from benchmarks.submission_composition.study import read,save,sha
import json

OUT=ROOT/'results/local-v5-private-endings-2026-11-19-v1'

def games():
    for g in read(ROOT/'data/public-top20-submitted-v5-2026-11-19-v1/manifest.json')['games']:
        assert sha(ROOT/g['path'])==g['sha256']
        yield 'arena-v5',g['id'],g['side'],ROOT/g['path']
    for panel in ['population','replication']:
        root=ROOT/f'results/sketch5-rc1-historical-{panel}-2026-11-19-v1/match'
        folders=sorted(root.iterdir());assert len(folders)==144
        for d in folders:
            _,seed,color,role=d.name.rsplit('-', 3)
            yield panel+'-'+role,d.name,color,d/'replay.json.gz'


def main():
    rows=[];series=defaultdict(list)
    for panel,ident,side,path in games():
        if path.suffix=='.gz':
            with gzip.open(path,'rt') as f:g=json.load(f)
        else:g=read(path)
        seat=int(side=='black');frames=g['frames'];turns=list(range(seat,len(frames)-1,2))
        actions={t:frames[t+1]['move'] for t in turns}
        views={t:frames[t][side] for t in turns}
        counts,old=count_game(views,actions,side)
        captures=defaultdict(list)
        for t in turns:
            private=views[t]
            own=''.join(p for p in private if p.isalpha() and p.isupper()==(side=='white')).lower()
            enemy=counts[t]
            assert enemy==sum(p.isalpha() and p.isupper()!=(side=='white') for p in frames[t]['board'])
            if enemy==1 and ('q' in own or 'r' in own):captures['versusBare'].append(t)
            if 2<=enemy<=3 and ('q' in own or 'r' in own):captures['versusTwoOrThree'].append(t)
            if len(own)==1:captures['ownBare'].append(t)
        assert captures['versusBare']==old
        pts=.5 if g['result']=='1/2-1/2' else float((g['result']=='1-0')==(side=='white'))
        row=dict(panel=panel,game=ident,side=side,points=pts,reason=g['reason'],path=str(path.relative_to(ROOT)),turns=len(turns),phases=captures,hash=sha(path))
        rows.append(row);series[panel].append(row)
    report={}
    for panel,subset in series.items():
        report[panel]={}
        for key in ('versusBare','ownBare','versusTwoOrThree'):
            active=[r for r in subset if r['phases'].get(key)]
            report[panel][key]=dict(games=len(active),turns=sum(len(r['phases'][key]) for r in active),
                    wins=sum(r['points']==1 for r in active),draws=sum(r['points']==.5 for r in active),losses=sum(r['points']==0 for r in active),
                    maximumAdditionalPoints=sum(1-r['points'] for r in active))
    OUT.mkdir(exist_ok=False);save(OUT/'games.json',rows);save(OUT/'summary.json',report)
    print(json.dumps(report))
if __name__=='__main__':main()
