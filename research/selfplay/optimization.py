"""PPO objective, kept separate from rollout generation and value targets."""
import torch


def ppo_loss(logits, selected, values, old_logprob, advantage, returns,
             clip=0.2, value_weight=0.5, entropy_weight=0.01):
    if not 0 < clip < 1:
        raise ValueError("Invalid PPO clipping range")
    for tensor in (values, old_logprob, advantage, returns):
        if not torch.isfinite(tensor).all():
            raise ValueError("Nonfinite PPO input")
    policy = torch.distributions.Categorical(logits=logits)
    logprob = policy.log_prob(selected)
    if not torch.isfinite(logprob).all():
        raise ValueError("Selected action must have finite probability")
    logratio = logprob - old_logprob.detach()
    ratio = logratio.exp()
    if not torch.isfinite(ratio).all():
        raise ValueError("Nonfinite probability ratio")
    advantage = advantage.detach()
    policy_loss = -torch.minimum(ratio * advantage, ratio.clamp(1-clip, 1+clip) * advantage).mean()
    value_loss = (values - returns.detach()).square().mean()
    entropy = policy.entropy().mean()
    loss = policy_loss + value_weight * value_loss - entropy_weight * entropy
    if not torch.isfinite(loss):
        raise ValueError("Nonfinite PPO loss")
    return loss, {"policyLoss": policy_loss.detach(), "valueLoss": value_loss.detach(),
                  "entropy": entropy.detach(), "approximateKl": ((ratio-1)-logratio).mean().detach(),
                  "clipFraction": ((ratio-1).abs() > clip).float().mean().detach()}
