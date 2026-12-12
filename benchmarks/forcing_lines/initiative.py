"""Private attacking-plan proposal and independent assessment, without game-result inputs."""
from pathlib import Path
import ctypes as C
import random
import time

from benchmarks.checkpoint_routing.paired_reply import restore
from benchmarks.forcing_lines.kernel import P_TEXT,P_INT,INTEGER,TEXT,strings


class Initiative:
    def __init__(self,path):
        self.lib=C.CDLL(str(path))
        self.lib.initiative_plans.argtypes=[P_TEXT,INTEGER,TEXT,TEXT,C.POINTER(C.c_char),P_INT]
        self.lib.initiative_evaluate.argtypes=[P_TEXT,INTEGER,TEXT,TEXT,TEXT,P_INT]

    def plans(self,worlds,view,original):
        words=C.create_string_buffer(24)
        stats=(INTEGER*3)()
        status=self.lib.initiative_plans(strings(worlds),len(worlds),view.encode(),original.encode(),words,stats)
        if status!=1:
            raise ValueError('inconsistent private attack proposal')
        vals=[words.raw[i:i+6].split(b'\0')[0].decode() for i in range(0,24,6)]
        return dict(live=stats[0],candidate=vals[:2],control=vals[2:],witnesses=[stats[1],stats[2]])

    def evaluate(self,worlds,view,script):
        stats=(INTEGER*3)()
        code=self.lib.initiative_evaluate(strings(worlds),len(worlds),view.encode(),*(m.encode() for m in script),stats)
        if code!=1:
            raise ValueError('inconsistent private attack assessment')
        return dict(live=stats[0],wins=stats[1],kingExposures=stats[2])


def proposals(engine,game,p,idx):
    reports=[]
    for row in game['rows']:
        original=row['move']
        ply=row['ply']
        view=game['observations'][ply]
        t=time.perf_counter()
        offer=engine.plans(row['roots'],view,original)
        result=dict(move=original,ply=ply,roots=len(row['roots']),offer=offer,chosen=original,
                    discoverySeconds=time.perf_counter()-t)
        reports.append(result)
        script=offer['candidate']
        if not script[0] or script[0]==original or offer['witnesses'][0]<=offer['witnesses'][1]:
            continue
        start=time.perf_counter()
        seed=p['seed']+idx*10000+ply
        history=dict(side=game['side'],observations=game['observations'][:ply+1],
                     ownMoves={k:v for k,v in game['ownMoves'].items() if int(k)<ply})
        belief,legal=restore(history,seed)
        assert original in legal and script[0] in legal
        n=belief.size()
        worlds=belief.get_by_index(random.Random(seed+1).sample(range(n),min(512,n))) if n else []
        a=engine.evaluate(worlds,view,script)
        control=[original,offer['control'][1]]
        o=engine.evaluate(worlds,view,control)
        assert a['live']==o['live']
        result.update(worlds=n,assessed=[a,o],validationSeconds=time.perf_counter()-start)
        if 2*a['wins']>a['live'] and a['wins']>o['wins'] and a['kingExposures']<=o['kingExposures']:
            result.update(chosen=script[0],commit=script,validationRoots=worlds)
    return reports
