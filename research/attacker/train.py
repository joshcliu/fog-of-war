"""GPU behavior cloning, then terminal-reward PPO; no evaluation game is trained on."""
import json
import math
from pathlib import Path
import random
import time
import numpy as np
import torch
from torch.nn import functional as F
from .policy import Policy, batch


def save_model(path, model):
    torch.save({'state': {k: v.detach().cpu() for k,v in model.state_dict().items()}}, path)


def evaluate(model, rows):
    model.eval(); nll = 0.; correct = 0; uniform = 0.
    with torch.no_grad():
        for start in range(0, len(rows), 128):
            part = rows[start:start+128]; logits, _ = model(*batch(part, 'cuda'))
            labels = torch.tensor([r['selected'] for r in part], device='cuda')
            nll += float(F.cross_entropy(logits, labels, reduction='sum'))
            correct += int((logits.argmax(-1) == labels).sum())
            uniform += sum(math.log(len(r['actions'])) for r in part)
    return {'nll': nll/len(rows), 'uniformNll': uniform/len(rows), 'top1': correct/len(rows), 'rows': len(rows)}


def warmstart(splits, out, progress):
    torch.manual_seed(798026); np.random.seed(798026); random.seed(798026)
    model = Policy().cuda(); optimizer = torch.optim.Adam(model.parameters(), lr=3e-4)
    rng = np.random.default_rng(798026); best = math.inf; history = []
    for epoch in range(12):
        model.train(); order = rng.permutation(len(splits['train']))
        for start in range(0, len(order), 128):
            part = [splits['train'][int(i)] for i in order[start:start+128]]
            logits, _ = model(*batch(part, 'cuda'))
            labels = torch.tensor([r['selected'] for r in part], device='cuda')
            loss = F.cross_entropy(logits, labels)
            if not torch.isfinite(loss): raise ValueError('Nonfinite imitation loss')
            optimizer.zero_grad(); loss.backward(); torch.nn.utils.clip_grad_norm_(model.parameters(), 1.); optimizer.step()
        report = evaluate(model, splits['validation']); report['epoch'] = epoch+1; history.append(report)
        if report['nll'] < best:
            best = report['nll']; save_model(out/'warmstart.pt', model)
        progress(status='imitation training', epoch=epoch+1, validation=report)
    model.load_state_dict(torch.load(out/'warmstart.pt', weights_only=True)['state'])
    test = evaluate(model, splits['test'])
    passed = test['rows'] >= 200 and test['nll'] <= .9 * test['uniformNll'] and math.isfinite(test['nll'])
    report = {'epochs': history, 'test': test, 'passesGate': passed,
              'selection': 'Lowest validation NLL among exactly twelve epochs; test inspected once'}
    (out/'imitation-summary.json').write_text(json.dumps(report, indent=2)+'\n')
    return model, passed


def advantages(rows, terminal_reward, gamma=.99, lam=.95):
    gae = 0.; next_value = 0.
    for i in range(len(rows)-1, -1, -1):
        reward = terminal_reward if i == len(rows)-1 else 0.
        delta = reward + gamma*next_value - rows[i]['value']
        gae = delta + gamma*lam*gae
        rows[i]['advantage'] = gae; rows[i]['return'] = gae + rows[i]['value']
        next_value = rows[i]['value']


def update(model, optimizer, rows, rng):
    adv = np.array([r['advantage'] for r in rows]); scale = max(float(adv.std()), 1e-6)
    for row in rows: row['normalizedAdvantage'] = (row['advantage']-float(adv.mean()))/scale
    losses = []; kls = []
    model.train()
    for epoch in range(4):
        order = rng.permutation(len(rows))
        for start in range(0, len(rows), 128):
            part = [rows[int(i)] for i in order[start:start+128]]
            logits, values = model(*batch(part, 'cuda'))
            dist = torch.distributions.Categorical(logits=logits)
            selected = torch.tensor([r['selected'] for r in part], device='cuda')
            old = torch.tensor([r['logprob'] for r in part], device='cuda')
            adv_t = torch.tensor([r['normalizedAdvantage'] for r in part], device='cuda', dtype=torch.float32)
            returns = torch.tensor([r['return'] for r in part], device='cuda', dtype=torch.float32)
            logp = dist.log_prob(selected); ratio = (logp-old).exp()
            loss = -torch.minimum(ratio*adv_t, ratio.clamp(.8, 1.2)*adv_t).mean()
            loss = loss + .5*F.mse_loss(values, returns) - .01*dist.entropy().mean()
            if not torch.isfinite(loss): raise ValueError('Nonfinite PPO loss')
            optimizer.zero_grad(); loss.backward(); torch.nn.utils.clip_grad_norm_(model.parameters(), .5); optimizer.step()
            losses.append(float(loss)); kls.append(float(((ratio-1)-(logp-old)).mean().detach()))
        if np.mean(kls[-max(1, math.ceil(len(rows)/128)):]) > .03: break
    return {'loss': float(np.mean(losses)), 'approxKl': float(np.mean(kls)), 'epochs': epoch+1, 'decisions': len(rows)}
