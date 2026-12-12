"""Read-only recurrent-context ablation; receives private tensors only.

This is not a playing policy. Short windows remove recurrent context while
retaining the original current features and privately derived legal actions.
Castling rights and the latest own move therefore remain known in every arm.
"""
import numpy as np
import torch


@torch.no_grad()
def snapshot(model, history, actions, device, window=None):
    if not isinstance(history, np.ndarray) or history.ndim != 4 or history.shape[1:] != (23, 8, 8) or len(history) == 0:
        raise ValueError('Expected nonempty private event history')
    if not np.isfinite(history).all(): raise ValueError('Nonfinite private input')
    if not isinstance(actions, np.ndarray) or actions.ndim != 2 or actions.shape[1] != 3 or len(actions) == 0:
        raise ValueError('Expected privately derived action coordinates')
    if actions.dtype.kind not in 'iu' or not ((actions[:, :2] >= 0) & (actions[:, :2] < 64)).all() or not ((actions[:, 2] >= 0) & (actions[:, 2] < 5)).all():
        raise ValueError('Invalid action encoding')
    if window is not None and (not isinstance(window, int) or isinstance(window, bool) or window < 1):
        raise ValueError('Context window must be a positive integer or full history')
    selected = history if window is None else history[-window:]
    model.eval()
    features = torch.as_tensor(selected[:, None], device=device)
    states, spatial = model.sequence(features)
    logits, values = model.decision(states[-1], spatial[-1],
        torch.as_tensor(actions[None], device=device), torch.ones(1, len(actions), dtype=torch.bool, device=device))
    logprob = logits.log_softmax(-1)[0].cpu().numpy().astype(np.float64)
    if not np.isfinite(logprob).all() or not torch.isfinite(values).all(): raise ValueError('Nonfinite probe output')
    probability = np.exp(logprob); probability /= probability.sum()
    return dict(probability=probability.tolist(), logprob=logprob.tolist(), value=float(values[0]),
                eventsUsed=len(selected), topIndex=int(np.argmax(probability)))


def compare(full, truncated):
    p = np.asarray(full['probability']); q = np.asarray(truncated['probability'])
    if p.shape != q.shape: raise ValueError('Ablation changed the legal action set')
    return dict(totalVariation=float(np.abs(p-q).sum()/2),
        klFullToTruncated=float(np.sum(p * (np.asarray(full['logprob']) - np.asarray(truncated['logprob'])))),
        topActionChanged=full['topIndex'] != truncated['topIndex'],
        valueDifference=truncated['value'] - full['value'])
