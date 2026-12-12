"""Independent local review. Replay validation privately before scoring true-board risk."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import numpy as np
import torch
from referee import FowBoard, observation, fow_moves
from benchmarks.compute_slot import compute_slot
from benchmarks.private_teacher.fit import read, sha, stream, write
from benchmarks.private_teacher.heldout import replay, metrics
from benchmarks.private_teacher.reveal_fit import labels
from benchmarks.private_teacher.shadow_actions import exposed
from research.selfplay.bot import load
from research.selfplay.reveal_auxiliary import RevealHead
from research.selfplay.sequence_batched import sequence_batched


def review_model(plan, folder, selected):
    epochs = [read(folder / f'epoch-{i:03d}.json') for i in range(1,plan['epochs']+1)]
    for epoch in epochs:
        assert sha(ROOT/epoch['checkpoint']) == epoch['sha256']
    assert selected == min(epochs, key=lambda r: (r['validation']['nll'],r['epoch']))
    model = load(ROOT / selected['checkpoint'])
    head = None
    if 'head' in selected:
        assert sha(ROOT / selected['head']) == selected['headSha256']
        head = RevealHead(plan['memorySize'])
        head.load_state_dict(torch.load(ROOT / selected['head'], map_location='cpu', weights_only=True))
        head.eval()
    return model, head


@torch.no_grad()
def reveal_metrics(model, head, private):
    example = stream(private, '*')
    ts, actions, targets = labels(private)
    if not len(ts):
        return Counter()
    hidden, spatial = sequence_batched(model, torch.from_numpy(example['features'])[:,None])
    y = torch.tensor(targets, dtype=torch.long)
    estimate = head(hidden[ts,0],spatial[ts,0],torch.from_numpy(actions))
    logp = estimate[...,1:].log_softmax(-1).gather(-1,y.clamp_min(0)[...,None]).squeeze(-1)
    selected = y >= 0
    enemy = (y >= 1) & (y <= 6)
    return Counter(reveals=int(selected.sum()), revealLoss=-float(logp[selected].sum()),
                   enemyReveals=int(enemy.sum()),enemyLoss=-float(logp[enemy].sum()))


def family_intervals(control, treatment, seed):
    rng = np.random.default_rng(seed)
    assert list(control) == list(treatment) and len(control)==64
    def matrix(data):
        return np.array([[v['risk'],v['turns'],v['lateRisk'],v['lateTurns'],v['nll'],v['eligible']]
                         for v in data.values()],dtype=np.float64)
    a,b = matrix(control),matrix(treatment)
    indices = rng.integers(len(a),size=(5000,len(a)))
    def rates(x):
        return x[...,::2]/x[...,1::2]
    changes = rates(b[indices].sum(1))-rates(a[indices].sum(1))
    effect = rates(b.sum(0))-rates(a.sum(0))
    return {k: dict(delta=float(v), paired95=np.quantile(d,[.025,.975]).tolist())
            for k,v,d in zip(('riskPerTurn','riskPerTurnPly40','moveNll'),effect,changes.T)}


def run(plan_path,out):
    plan = read(plan_path)
    study = ROOT/plan['output']
    assert read(study/'protocol.json') == plan and read(study/'terminal.json')['provenancePassed']
    assert {name:sha(ROOT/name) for name in plan['hashes']} == read(study/'inputs-before.json') == read(study/'inputs-after.json')
    selection = read(study/'selection.json')
    collection = ROOT/plan['collection']
    val = [s for s in read(collection/'protocol.json')['games'] if s['split']=='validation']
    assert len(val)==64 and len({s['family'] for s in val})==64
    model_summaries={}
    saved_families={}
    game_rows={}
    for seed in plan['trainingSeeds']:
        for arm in ('control','reveal'):
            key=f'{arm}-{seed}'
            stored=read(study/key/'result.json')
            selected=selection['pairs'][str(seed)][arm]
            assert stored['selected']==selected and stored['testAccess'] is False
            model,head=review_model(plan,study/key,selected)
            pred=[]; times=[]; head_counts=Counter()
            # This complete first pass consumes only private inputs.
            for s in val:
                folder=collection/f"game-{s['index']:04d}"
                for side in ('white','black'):
                    if s['opponent']!='selfplay' and (side=='white')!=s['teacherWhite']:
                        continue
                    private=read(folder/(side+'-private.json'))
                    rows,costs=replay(model,private,compare_sequence=True)
                    for r in rows:
                        r.update(family=s['family'],side=side,index=s['index'],
                                 legal=private['decisions'][str(r['ply'])]['legal'],
                                 privateView=private['observations'][r['ply']])
                    pred.extend(rows);times.extend(costs)
                    if head is not None:
                        head_counts.update(reveal_metrics(model,head,private))
            write(out/(key+'-predictions.json'),pred)
            replayed=metrics(pred)
            for name,val_metric in selected['validation'].items():
                assert np.isclose(replayed[name],val_metric,atol=2e-5), (key,name,replayed[name],val_metric)
            families=defaultdict(Counter); teacher_risk=0
            # Referee truth enters after predictions are written. Per-action risk
            # labels can be reused across all four models on the identical position.
            for r in pred:
                index,ply=r['index'],r['ply']
                rowkey=index,ply
                if rowkey not in game_rows:
                    if index not in game_rows:
                        game_rows[index]=read(collection/f'game-{index:04d}/referee.json')
                    ref=game_rows[index]
                    truth=FowBoard(ref['frames'][ply]['fen'])
                    assert observation(truth,truth.turn)==ref['frames'][ply][r['side']]==r['privateView']
                    assert set(r['legal'])=={m.uci() for m in fow_moves(truth)}
                    assert r['legal'][r['target']]==ref['moves'][ply]
                    game_rows[rowkey]=[int(exposed(truth,m)) for m in r['legal']]
                actual=game_rows[rowkey]
                logp=np.asarray(r['logProbabilities'])
                risk=float(np.dot(np.exp(logp),actual))
                assert -1e-6<=risk<=1.000002
                teacher_risk+=actual[r['target']]
                f=families[r['family']]
                f.update(dict(risk=risk, turns=1, lateRisk=risk if ply>=40 else 0., lateTurns=int(ply>=40),
                              nll=r['nll'] if r['eligible'] else 0., eligible=int(r['eligible'])))
            total=sum(families.values(),Counter())
            model_summaries[key]=dict(metrics=replayed, expectedExposures=total['risk'],turns=total['turns'],
                teacherExposures=teacher_risk, lateExposures=total['lateRisk'],lateTurns=total['lateTurns'],
                cpuSecondsP99=float(np.quantile(times,.99)),cpuSecondsMaximum=max(times),
                cpuHost='local sequential replay',revealMetrics=dict(head_counts) if head is not None else None)
            saved_families[key]=dict(families)
    pairs={}
    admission=True
    for seed in plan['trainingSeeds']:
        control,reveal=[read(study/f'{mode}-{seed}/result.json') for mode in ('control','reveal')]
        assert all(control[k]==reveal[k] for k in ('initialActor','orderDigest','batchesPerEpoch'))
        ck,rk=f'control-{seed}',f'reveal-{seed}'
        pairs[seed]=family_intervals(saved_families[ck],saved_families[rk],21400103)
        c,r=model_summaries[ck]['metrics'],model_summaries[rk]['metrics']
        admission &= r['postOpeningTop3']>=plan['minLateTop3'] and r['nll'] < c['nll'] and r['nll']<=plan['maxUniformRatio']*r['uniformNll']
    assert bool(admission)==read(study/'terminal.json')['validationGate']
    write(out/'families.json',saved_families)
    write(out/'review.json',dict(passed=True, validationGate=bool(admission),seeds=pairs,models=model_summaries,
                                pins=len(plan['hashes']),reviewer=sha(Path(__file__)),gamesLaunched=0,
                                role='Development-validation replay. No prior test or fresh qualifying games opened.'))


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--plan',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    a=p.parse_args()
    with compute_slot('private-reveal-development-review'):
        torch.set_num_threads(1);torch.set_num_interop_threads(1)
        a.output.mkdir(exist_ok=False)
        run(a.plan,a.output)
