"""Reconstruct the full exact private forecasts for every weighted terminal loss."""
from concurrent.futures import ThreadPoolExecutor
import gzip
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.rc1_reply_posterior import study


def main(directory, review, forecast_plan):
    events=[(panel,e) for panel,r in review.items() for e in r['terminal'] if e['seat']==e['loser'] and e['weighted']]
    with TemporaryDirectory() as temp:
        out=Path(temp)
        study.qualify(forecast_plan,out)
        def reconstruct(item):
            panel,e=item;d=directory/'match'/e['game'];spec=study.read(d/'spec.json')
            side=e['seat'];seat=int(side=='black');idx=(e['ply']-1)//2
            with gzip.open(d/(side+'.jsonl.gz'),'rt') as f:trace=list(map(json.loads,f))
            assert trace[idx]['move']==e['losingMove'] and trace[idx]['replyApplied']
            case=dict(game=e['game'],color=side,selected=[idx],panel=panel,nativeSeed=spec['seed'])
            forecast=study.predict(case,d,out)[idx]
            labels=study.label(case,d,{str(idx):forecast})[0]
            assert e['losingMove'] in labels['losses']
            risks=forecast['moves'][e['losingMove']]
            assert risks[0]>0 and risks[2]>0
            safe_everywhere=[a for a,risk in forecast['moves'].items() if risk[0]==0]
            return dict(game=e['game'],panel=panel,color=side,ply=e['ply'],move=e['losingMove'],completeWorlds=forecast['worlds'],
                fresh=trace[idx]['freshWorlds'],rootHistories=trace[idx]['rootWorlds'],pmax=trace[idx]['pmax'],
                committedStrategy=trace[idx]['strategy'],fullUniformRisk=risks[0],fullLearnedRisk=risks[2],
                safestUniform=min(r[0] for r in forecast['moves'].values()),safestLearned=min(r[2] for r in forecast['moves'].values()),
                safeEverywhere=safe_everywhere,actualEscapes=len(e['safe']))
        with ThreadPoolExecutor(max_workers=2) as executor:return list(executor.map(reconstruct,events))


if __name__=='__main__':
    out=main(Path(sys.argv[1]),study.read(Path(sys.argv[2])),study.read(Path(sys.argv[3])))
    with Path(sys.argv[4]).open('x') as f:json.dump(out,f,indent=2);f.write('\n')
