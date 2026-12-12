"""Unwired native transaction primitive, applied only to a separate frozen copy."""
from hashlib import sha256
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def patch(text, expected):
    if sha256(text.encode()).hexdigest() != expected:
        raise ValueError('Unexpected native parent source')
    anchor = '    /// A node\'s current leaf value (perspective POV). For equivalence-checking'
    if text.count(anchor) != 1:
        raise ValueError('Native transaction anchor changed')
    return text.replace(anchor, (ROOT/'benchmarks/misty_tactical_refresh/leaf_batch.rs.inc').read_text() + anchor)
