"""Check the exact packaged selector, solver weights and deadline fallback on a private Linux turn."""
from collections import Counter
import json
import math
from pathlib import Path
from random import Random
import sys
from time import monotonic
from types import SimpleNamespace

package, fixture, destination = map(Path, sys.argv[1:])
sys.path[:0] = [str(package), str(package/"correctness/native"), str(package/"correctness/source/src"),
                str(package/"runtime/site-packages"), str(package/"vendor/mit-starter")]
import chess
import king_posterior
import king_support
from benchmarks.conditional_king.policy import predict
from benchmarks.misty_bridge.adapter import PrivateHistory
from benchmarks.misty_deadline_contract.adapter import LedgerEnumerator
from benchmarks.misty_fog_rules.repair import install_rules
from benchmarks.private_danger.histogram import king_square

install_rules()
data = json.loads(fixture.read_text())
white = data["side"] == "white"
private = PrivateHistory(white)
model, rates = king_posterior.load_model()
posterior = king_posterior.Instrument(white, model, rates)
ledger = LedgerEnumerator(white,729117000)
expiry = monotonic() + 110
for ply, view in enumerate(data["observations"]):
    own = chess.Move.from_uci(data["ownMoves"][str(ply-1)]) if ply and (ply%2==1)==white else None
    if own:
        assert own in private.legal_moves()
    obs = private.accept(view)
    posterior.observe(view)
    if ply:
        ledger.append(own,obs)
        ledger.advance(expiry)
        assert ledger.native.finished()
assert ledger.native.audit_queue() and ledger.size == 413
engine = SimpleNamespace(enumerator=ledger)
turn = SimpleNamespace(endpoint=ledger.snapshot.endpoint, digest=ledger.digest, search_deadline=monotonic()+5.)
original = ledger.sample_root_fens(n=32,rng=Random(729117777))
chosen = king_support.choose(engine,turn,original,posterior)
assert turn.king_support["used"] and len(set(chosen)) == 32 and chosen != original
assert king_support.choose(engine,turn,original,posterior) == chosen
piece = "k" if white else "K"
pool = ledger.native.get_by_index(list(range(ledger.size)))
counts = Counter(king_square(f,piece) for f in pool)
row = posterior.reader.features(counts)
target = dict(zip(row["squares"],predict(row,model),strict=True))
boards = [chess.Board(f) for f in reversed(chosen)]
chance = posterior.roots(boards, white)
observed = Counter()
for board, weight in zip(boards,chance.weights,strict=True):
    observed[board.king(not white)] += weight / len(boards)
assert observed.keys() == target.keys() and all(math.isclose(p,observed[s]) for s,p in target.items())
class Pass:
    def equilibrium_pass_reach_weighted(self, ids, side, weights):
        assert side == white and len(ids) == len(weights)
        self.weights = weights
recorder = Pass()
gadget = [1 + i/64 for i in range(32)]
chance.apply(recorder,list(range(32)),white,gadget)
assert recorder.weights == [a*b for a,b in zip(chance.weights,gadget)]
turn.search_deadline = monotonic()
assert king_support.choose(engine,turn,original,posterior) == original and posterior.support_weights is None
posterior.begin()
assert posterior.support_weights is None
with destination.open("x") as handle:
    json.dump(dict(boards=ledger.size,draw=32,locations=len(target),targets=target,actual=observed,
                   weightedPasses=1,deadlineFallback=True),handle,indent=2)
