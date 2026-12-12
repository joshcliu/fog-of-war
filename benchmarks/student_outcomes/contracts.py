"""Exercise the actual student trajectory and detect corrupt private data before dispatch."""
from copy import deepcopy
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT))
from benchmarks.student_outcomes.rollouts import collect
from benchmarks.student_outcomes.learn import audit_and_encode, actor_update, fit_ridge
from benchmarks.belief_value.data import save
from benchmarks.compute_slot import compute_slot
from research.selfplay.bot import load
import torch


def main():
    output=ROOT/'results/local-student-outcomes-contracts-2026-11-14-v2'
    modelinfo=json.loads((ROOT/'results/sketch5-private-teacher-fit-2026-11-14-v1/selection.json').read_text())['validationWinner']
    with compute_slot('student outcome contracts'):
        torch.set_num_threads(1)
        model=load(ROOT/modelinfo['checkpoint'])
        rows=[]
        with TemporaryDirectory() as temp:
            root=Path(temp)
            for i,style in enumerate(['capture','mirror','capture','mirror']):
                folder=root/str(i)
                folder.mkdir()
                spec=dict(index=i,seed=21615001+i,opponent=style,studentWhite=i<2,split='contract',fold=i)
                raw=collect(dict(maxPlies=768),spec,model,folder,None)
                rows.append(audit_and_encode(model,raw))
            for key in ('move','logp','view','outcome'):
                changed=deepcopy(raw)
                if key=='logp': changed['studentChoices'][0]['logp'] += .1
                elif key=='move': changed['studentChoices'][0]['move']='a1a1'
                elif key=='outcome': changed['reason']='invalid'
                else: changed['observations'][0]='?'*64
                try: audit_and_encode(model,changed)
                except AssertionError: pass
                else: raise AssertionError('Corrupted field accepted: '+key)
            for key in ('private','full'):
                for row in rows: row[key+'Baseline']=fit_ridge([g for g in rows if g is not row],key,20.)(row[key])
                info=actor_update(model,rows,key,dict(actorLearningRate=.0001),root)
                deployed=load(root/info['checkpoint'])
                assert any(not torch.equal(a,b) for a,b in zip(model.actor.parameters(),deployed.actor.parameters()))
                assert all(torch.equal(a,b) for a,b in zip(model.memory.parameters(),deployed.memory.parameters()))
        output.mkdir(exist_ok=False)
        save(output/'contracts.json',dict(passed=True,smokeGames=len(rows),privateReplayAndBehavior=True,
             corruptionRejected=['private observation','own action','behavior likelihood','terminal result'],
             cpuExportedBothArms=True,sourceModel=modelinfo['sha256']))
        print(output)


if __name__=='__main__':main()
