"""Retain complete admissible local stderr without changing referee limits.

The referee normally retains a 16 KiB rolling tail. That is useful for a UI but
cannot support a full decision audit. This local-only context retains up to the
existing 1 MiB game limit; overflow still emits the original warning and fails
the study. It changes neither the bot nor its protocol/clock rules.
"""
from contextlib import contextmanager
import json
from unittest.mock import patch


@contextmanager
def complete_diagnostics(referee):
    with patch.object(referee.StderrCapture, 'RETAIN', referee.StderrCapture.LIMIT):
        yield


def contracts(referee):
    capture = referee.StderrCapture
    prior = (capture.RETAIN, capture.LIMIT, capture.LINE_LIMIT)
    payload = b''.join((json.dumps({'event': 'decision', 'ply': i, 'detail': 'x' * 180}) + '\n').encode()
                       for i in range(400))
    assert len(payload) > prior[0] and len(payload) < prior[1]
    tail = capture(); tail.feed(payload)
    assert bytes(tail.excerpt) == payload[-prior[0]:] and not tail.exceeded
    with complete_diagnostics(referee):
        full = capture()
        for offset in range(0, len(payload), 997): full.feed(payload[offset:offset + 997])
        assert bytes(full.excerpt) == payload and not full.exceeded
        assert len([json.loads(x) for x in full.excerpt.splitlines()]) == 400
        assert (capture.LIMIT, capture.LINE_LIMIT) == prior[1:]
        excess = capture(); excess.feed(b'x\n' * (capture.LIMIT // 2 + 1))
        assert excess.exceeded and len(excess.excerpt) <= capture.LIMIT
        long_line = capture(); long_line.feed(b'x' * (capture.LINE_LIMIT + 1))
        assert long_line.exceeded
    assert (capture.RETAIN, capture.LIMIT, capture.LINE_LIMIT) == prior
    return dict(passed=True, completeRecords=400, payloadBytes=len(payload),
                ordinaryTailBytes=prior[0], retainedLimitBytes=prior[1],
                byteAndLineLimitsUnchanged=True, overflowRejected=True, restored=True)
