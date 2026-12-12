"""Observation-updated mixture of fixed forecasting experts, opt-in only.

Three untrained experts only; no neural predictions or fitting.
Equal starting mass, no fitted coefficients or forgetting. For the same sequence
of supported, commonly bucketed observations, cumulative mixture log loss is
at most the best fixed expert's loss plus log(K). This prediction identity is
not a gameplay or true-belief-coverage guarantee.
"""
from copy import deepcopy
import math

from .forecast import condition, digest, OTHER

EXPERTS = ('distinct', 'uniform_actions', 'native')


def logsumexp(values):
    largest = max(values)
    return largest + math.log(sum(math.exp(v-largest) for v in values))


class NativeObservationMixture:
    def __init__(self):
        self._log_weights = {name: -math.log(len(EXPERTS)) for name in EXPERTS}
        self._losses = {name: 0. for name in EXPERTS}
        self._mixture_loss = 0.
        self._rounds = 0
        self._last_endpoint = -1
        self._pending = None

    def summary(self):
        return dict(rounds=self._rounds, expertWeights={k:math.exp(v) for k,v in self._log_weights.items()},
            expertLosses=dict(self._losses), mixtureLoss=self._mixture_loss,
            excessOverBest=self._mixture_loss-min(self._losses.values()),
            fixedExpertBound=math.log(len(EXPERTS)), pending=self._pending is not None)

    def prepare(self, prediction):
        if self._pending is not None:
            raise ValueError('An observation is still awaited')
        if prediction['endpoint'] <= self._last_endpoint:
            raise ValueError('Repeated or stale forecast')
        if not prediction['supported']:
            return dict(supported=False, reason=prediction['reason'], token=None, observations=None)
        distributions = prediction['observations']
        if set(distributions) != set(EXPERTS):
            raise ValueError('Expected exactly the three preregistered experts')
        labels = set(distributions[EXPERTS[0]])
        if OTHER not in labels or len(labels) < 2:
            raise ValueError('Missing common observation buckets')
        for dist in distributions.values():
            if set(dist) != labels or abs(sum(dist.values())-1) > 1e-10:
                raise ValueError('Expert outcomes or normalization differ')
            if any(not math.isfinite(v) or v <= 0 for v in dist.values()):
                raise ValueError('Expert must give every common bucket positive probability')
        mixture = {label: math.exp(logsumexp([self._log_weights[k]+math.log(distributions[k][label])
                                            for k in EXPERTS])) for label in labels}
        if abs(sum(mixture.values())-1) > 1e-10:
            raise ValueError('Mixture normalization failed')
        token = digest(dict(query=prediction['queryDigest'], endpoint=prediction['endpoint'],
                            distributions=distributions, round=self._rounds))
        # Caller mutations to a returned forecast cannot change the prediction
        # on which the later observation update is charged.
        self._pending = dict(token=token, prediction=deepcopy(prediction), mixture=mixture)
        return dict(supported=True, token=token, observations=dict(mixture),
                    queryDigest=prediction['queryDigest'], endpoint=prediction['endpoint'])

    def observe(self, token, actual_observation):
        if self._pending is None or token != self._pending['token']:
            raise ValueError('No matching sealed prediction')
        pending = self._pending; prediction = pending['prediction']
        label = actual_observation if actual_observation in pending['mixture'] else OTHER
        logs = {k:math.log(prediction['observations'][k][label]) for k in EXPERTS}
        mixture_logp = logsumexp([self._log_weights[k]+logs[k] for k in EXPERTS])
        updated = {k:self._log_weights[k]+logs[k]-mixture_logp for k in EXPERTS}
        losses = {k:self._losses[k]-logs[k] for k in EXPERTS}
        mixture_loss = self._mixture_loss-mixture_logp
        if mixture_loss > min(losses.values())+math.log(len(EXPERTS))+1e-8:
            raise ValueError('Fixed-expert log-loss identity failed')
        advisory = condition(prediction, prediction['queryDigest'], prediction['endpoint'], actual_observation)
        weights = None
        if advisory['supported']:
            groups = advisory['weights']; states = set(groups[EXPERTS[0]])
            if any(set(groups[k]) != states for k in EXPERTS):
                raise ValueError('Experts condition on different state supports')
            weights = {fen:sum(math.exp(updated[k])*groups[k][fen] for k in EXPERTS) for fen in states}
            if abs(sum(weights.values())-1) > 1e-10 or min(weights.values()) < .5/len(weights)-1e-12:
                raise ValueError('Conditional mixture lost normalization or uniform support')
        # Commit only after the whole observation/posterior transaction validates.
        self._log_weights, self._losses = updated, losses
        self._mixture_loss = mixture_loss; self._rounds += 1
        self._last_endpoint = prediction['endpoint']; self._pending = None
        return dict(supported=advisory['supported'], reason=advisory.get('reason'),
            weights=weights, observationBucket=label, observationProbability=math.exp(mixture_logp),
            diagnostics=self.summary(), beliefChanged=False, cumulativeStatePosterior=False)
