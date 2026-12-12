"""Independent likelihood, all saved draws, and paired-family gate review."""
import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(ROOT / 'vendor/mit-starter')]
import numpy as np
import torch
from benchmarks.inventory_learning.data import facts_from_private
from benchmarks.inventory_learning.learning_data import ARMS, load_games, read, save, sha
from benchmarks.joint_belief.evaluate import check_observation, context_indices
from benchmarks.joint_belief.fit import setup
from benchmarks.joint_belief.inventory_review import possible
from benchmarks.joint_belief.review import bootstrap
from research.selfplay.inventory_decoder import InventoryConstraints, log_prob
from research.selfplay.joint_belief import Constraints, JointBelief


@torch.no_grad()
def likelihood(model, games, expected, decoder):
    assert [r['id'] for r in expected] == [g['id'] for g in games]
    maximum = 0.
    decisions = 0
    for game, reference in zip(games, expected):
        assert reference['group'] == game['group']
        for stream, saved in zip(game['streams'], reference['streams']):
            f = torch.tensor(stream['features'], dtype=torch.float32)[:, None]
            h, z = model.sequence(f)
            times = torch.tensor(stream['decisions'])
            target = torch.tensor(stream['targets'])
            if decoder == 'inventory':
                constraints = InventoryConstraints(f[times, 0], facts_from_private(stream, stream['side']))
                values = log_prob(model, h[times, 0], z[times, 0], target, constraints)
            else:
                constraints = Constraints.from_private(f[times, 0], stream['enemy_totals'][stream['decisions']])
                values = model.log_prob(h[times, 0], z[times, 0], target, constraints)
            hidden = (f[times, 0, 12] == 0).sum((1, 2))
            loss = -values / hidden.clamp_min(1)
            assert saved['side'] == stream['side'] and saved['times'] == times.tolist()
            assert saved['valid'] == (hidden > 0).tolist()
            error = float(np.max(np.abs(loss.numpy()-np.asarray(saved['nll']))))
            assert error < 2e-4, (game['id'], stream['side'], error)
            maximum = max(maximum, error)
            decisions += len(times)
        for phase, lower in (('all', 0), ('post', 24), ('late', 80)):
            means = []
            for stream in reference['streams']:
                values = [v for t,v,k in zip(stream['times'],stream['nll'],stream['valid']) if k and t>=lower]
                if values:
                    means.append(float(np.mean(values)))
            assert reference['values'][phase] == (float(np.mean(means)) if means else None)
    return dict(decisions=decisions, maximumAbsoluteDifference=maximum)


def samples(games, expected, folder, decoder):
    assert [r['id'] for r in expected] == [g['id'] for g in games]
    result = read(folder / 'result.json')
    assert sha(folder / 'draws.npz') == result['drawsSha256']
    count = invalid = contexts = 0
    with np.load(folder / 'draws.npz', allow_pickle=False) as draws:
        used = set()
        for game, saved in zip(games, expected):
            assert saved['group'] == game['group']
            for stream, recorded in zip(game['streams'], saved['streams']):
                assert stream['side'] == recorded['side']
                assert [e['index'] for e in recorded['examples']] == context_indices(stream)
                for example in recorded['examples']:
                    index = example['index']
                    ply = int(stream['decisions'][index])
                    assert example['ply'] == ply and example['rawKey'] not in used
                    used.add(example['rawKey'])
                    raw = draws[example['rawKey']]
                    assert raw.shape == (64,64) and raw.dtype == np.int8
                    assert ((raw>=0)&(raw<=6)).all()
                    check_observation(raw, stream, ply)
                    facts = facts_from_private(stream, stream['side'], [ply])[0]
                    permitted = np.asarray([possible(row, facts.captures, stream['side'], ply) for row in raw])
                    assert int((~permitted).sum()) == example['invalidInventories']
                    if decoder == 'inventory':
                        assert permitted.all()
                    histogram = (raw[:,:,None] == np.arange(7)[None,None]).sum(0)
                    assert np.array_equal(histogram, np.asarray(example['histogram']))
                    assert len(np.unique(raw,axis=0)) == example['uniquePlacements']
                    target = stream['targets'][index]
                    hidden = ~stream['features'][ply,12].reshape(64)
                    error = ((histogram/64-np.eye(7)[target])**2).sum(-1)
                    for field, mask in (('all', hidden), ('occupied',hidden&(target>0))):
                        assert example['values'][field] == (float(error[mask].mean()) if mask.any() else None)
                    count += len(raw); invalid += int((~permitted).sum()); contexts += 1
            for field in ('all','occupied'):
                sides = []
                for stream in saved['streams']:
                    values = [e['values'][field] for e in stream['examples'] if e['values'][field] is not None]
                    if values:
                        sides.append(float(np.mean(values)))
                assert saved['values'][field] == (float(np.mean(sides)) if sides else None)
        assert set(draws.files) == used
    assert contexts == result['sampledContexts'] and invalid == result['invalidInventories']
    return dict(draws=count, contexts=contexts, invalidInventories=invalid, currentObservationsPassed=True)


def assess(plan, output):
    setup()
    folder = ROOT / plan['output']
    selected = read(folder / 'selected-before-test.json')
    validation, _ = load_games(folder, {'validation'})
    test, test_pins = load_games(folder, {'test'})
    index = read(folder/'data-index.json')
    allowed = {s['path']:s['sha256'] for g in index['games'] if g['split'] in ('train','validation') for s in g['streams']}
    summaries, pins = {}, {}
    for seed in plan['fit']['seeds']:
        initials = []
        for arm in ARMS:
            key = f'{arm}-{seed}'
            fit = read(folder/key/'result.json')
            assert fit['testFilesOpened']==0 and fit['openedDataFiles']==allowed
            assert len(fit['epochs'])==plan['fit']['epochs'] and fit['validationConstraint']=='inventory'
            for epoch in fit['epochs']:
                for path,digest in ((epoch['checkpoint'],epoch['sha256']),(epoch['validationPath'],epoch['validationSha256'])):
                    assert sha(ROOT/path)==digest; pins[path]=digest
                val = read(ROOT/epoch['validationPath'])
                assert epoch['validationPostNll']==float(np.mean([r['values']['post'] for r in val if r['values']['post'] is not None]))
            chosen = min(fit['epochs'], key=lambda x:(x['validationPostNll'],x['epoch']))
            assert chosen==fit['selected']==selected[key]
            assert sha(folder/key/'initial.pt')==fit['initialSha256']
            initials.append(torch.load(folder/key/'initial.pt',map_location='cpu',weights_only=True))
            model = JointBelief().eval()
            model.load_state_dict(torch.load(ROOT/chosen['checkpoint'],map_location='cpu',weights_only=True)['state'])
            val_audit = likelihood(model, validation, read(ROOT/chosen['validationPath']), 'inventory')
            for decoder in (('inventory','raw') if arm=='raw_train' else ('inventory',)):
                name = f'{key}-{decoder}'
                path = folder/('evaluate-'+name)
                result = read(path/'result.json')
                assert result['openedDataFiles']==test_pins and result['selected']==chosen
                timings = result['latency']
                assert len(timings)==96 and all(t['seconds']>0 for t in timings)
                assert result['latencyP95Seconds']==float(np.percentile([t['seconds'] for t in timings],95))
                expected = read(path/'test-likelihoods.json')
                actual = likelihood(model,test,expected,decoder)
                sample_audit = samples(test,read(path/'test-samples.json'),path,decoder)
                assert result['postNll']==float(np.mean([r['values']['post'] for r in expected if r['values']['post'] is not None]))
                summaries[name] = dict(validationReplay=val_audit,testReplay=actual,sampleAudit=sample_audit,
                    postNll=result['postNll'],latencyP95Seconds=result['latencyP95Seconds'])
                save(output/(name+'-audit.json'),summaries[name])
        assert initials[0].keys()==initials[1].keys()
        assert all(torch.equal(initials[0][key],initials[1][key]) for key in initials[0])
    comparisons = {}
    spec = plan['evaluation']
    for seed in plan['fit']['seeds']:
        ca = folder/f'evaluate-inventory_train-{seed}-inventory'
        cb = folder/f'evaluate-raw_train-{seed}-inventory'
        candidate,control = [read(p/'test-likelihoods.json') for p in (ca,cb)]
        gain = bootstrap(candidate,[r['values']['post'] for r in candidate],[r['values']['post'] for r in control],
                         spec['bootstrapSeed'],spec['bootstrapDraws'])
        relative = gain['gain']/float(np.mean([r['values']['post'] for r in control if r['values']['post'] is not None]))
        candidate_samples = read(ca/'test-samples.json')
        brier = {}
        for decoder in ('inventory','raw'):
            control_samples = read(folder/f'evaluate-raw_train-{seed}-{decoder}'/'test-samples.json')
            assert [r['id'] for r in candidate_samples]==[r['id'] for r in control_samples]
            brier[decoder] = {field:bootstrap(candidate_samples,[r['values'][field] for r in candidate_samples],
                [r['values'][field] for r in control_samples],spec['bootstrapSeed'],spec['bootstrapDraws'])
                for field in ('all','occupied')}
        fast = summaries[f'inventory_train-{seed}-inventory']['latencyP95Seconds']<=spec['maximumCpuP95Seconds']
        passed = relative>=spec['minimumRelativeNllImprovement'] and gain['interval95'][0]>0 and fast and all(
            x['gain']>=0 for v in brier.values() for x in v.values())
        comparisons[str(seed)] = dict(passed=passed,nll=gain,relativeNllImprovement=relative,
                                     sampledBrier=brier,latencyPassed=fast)
    save(output/'result.json',dict(integrityPassed=True,scientificGatePassed=all(r['passed'] for r in comparisons.values()),
        comparisons=comparisons,modelReviews=summaries,checkpointPins=pins,realGameModelTrained=True,
        strengthEvidence=False,automaticGames=False,defaultChanged=False))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--plan',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    assess(read(args.plan),args.output)
