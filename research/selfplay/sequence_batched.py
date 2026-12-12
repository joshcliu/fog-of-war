"""Opt-in training-only sequence encoding candidate, not used by the live pilot.

Batch the independent spatial encoder across time; retain the identical ordered
GRUCell recurrence. No model weights, information, actions or loss terms change.
Runtime/gradient equivalence and throughput must pass a separate remote protocol.
"""
import torch


def sequence_batched(model, features, initial=None):
    if features.ndim!=5 or not features.shape[0] or not features.shape[1]:
        raise ValueError('Expected nonempty T,B,C,H,W private sequence')
    steps,batch=features.shape[:2]
    encoded=model.encoder(features.reshape(steps*batch,*features.shape[2:]))
    summaries=model.summary(encoded).reshape(steps,batch,-1)
    hidden=model.initial_state(batch,features.device) if initial is None else initial
    states=[]
    for summary in summaries:
        hidden=model.memory(summary,hidden);states.append(hidden)
    spatial=encoded.flatten(2).transpose(1,2).reshape(steps,batch,64,32)
    return torch.stack(states),spatial
