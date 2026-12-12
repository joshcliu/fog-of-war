"""Private-history and sampled-world encodings for a root-value diagnostic.

Referee boards, outcomes, game IDs, seeds and ledger hashes are not inputs.
FENs here are the independently audited private belief samples, not true FENs.
"""
import math
import numpy as np

ALPHABET = '?-PNBRQKpnbrqk'
PIECES = '-PNBRQKpnbrqk'
OPPONENTS = ('v5', 'incumbent', 'auxiliary')
ALLOWED = {'side', 'view', 'memory', 'ages', 'clock', 'ply', 'opponentPolicy',
           'searchValue', 'worldCount', 'complete', 'truncated', 'roots', 'policy',
           'legal', 'boards'}


def advance_memory(memory, last, observations, start_ply):
    memory = list(memory); last = list(last)
    for ply, view in enumerate(observations, start_ply):
        assert len(view) == 64 and set(view) <= set(ALPHABET)
        for square, piece in enumerate(view):
            if piece != '?': memory[square] = piece; last[square] = ply
    return ''.join(memory), last


def pack_fen(fen, black):
    parts = fen.split(); assert len(parts) == 6
    assert parts[1] == ('b' if black else 'w')
    # C-level replacements expand FEN runs. No chess engine or true board is
    # needed to encode the sampled piece placement.
    text = parts[0].replace('/', '')
    for number in range(1, 9): text = text.replace(str(number), '-'*number)
    assert len(text) == 64 and set(text) <= set(PIECES)
    # FEN ranks are 8..1; canonical features are our home rank..opponent's.
    if not black: text = ''.join(text[i:i+8] for i in range(56, -1, -8))
    else: text = text.swapcase()
    tokens = np.fromiter((PIECES.index(piece) for piece in text), dtype=np.uint8, count=64)
    rights = parts[2]
    order = 'kqKQ' if black else 'KQkq'
    bits = sum((1 << i) for i, symbol in enumerate(order) if symbol in rights)
    ep = 0
    if parts[3] != '-':
        square = ord(parts[3][0])-97+8*(int(parts[3][1])-1)
        assert 0 <= square < 64
        ep = (square ^ 56 if black else square)+1
    halfmove = int(parts[4]); assert halfmove >= 0
    return tokens, np.array([bits, ep, min(100, halfmove)], dtype=np.uint8)


def encode(feature):
    assert set(feature) == ALLOWED, 'Feature allowlist violated'
    black = feature['side'] == 'black'; assert feature['side'] in ('white', 'black')
    view, memory, ages = feature['view'], feature['memory'], feature['ages']
    assert len(view) == len(memory) == len(ages) == 64
    canonical = lambda c: c.swapcase() if black else c
    context = np.zeros((29, 8, 8), dtype=np.float32)
    for square, (piece, remembered, age) in enumerate(zip(view, memory, ages)):
        target = square ^ 56 if black else square
        assert age >= 0
        context[ALPHABET.index(canonical(piece)), target//8, target%8] = 1.
        context[14+ALPHABET.index(canonical(remembered)), target//8, target%8] = 1.
        context[28, target//8, target%8] = min(1., math.log1p(age)/math.log(257))
    boards = feature['boards']; assert 0 <= len(boards) <= 256
    pieces = np.zeros((256, 64), dtype=np.uint8)
    attributes = np.zeros((256, 3), dtype=np.uint8)
    mask = np.zeros(256, dtype=np.bool_)
    for index, fen in enumerate(boards):
        pieces[index], attributes[index] = pack_fen(fen, black); mask[index] = True
    value = feature['searchValue']; policy = feature['policy']
    assert value is None or math.isfinite(value)
    assert all(math.isfinite(p) and p >= 0 for p in policy.values())
    if policy: assert abs(sum(policy.values())-1.) < 1e-8
    entropy = -sum(p*math.log(p) for p in policy.values() if p > 0)/math.log(max(2, len(policy)))
    numeric = [0. if value is None else min(1., max(-1., value)), float(value is None),
               min(2., max(0., feature['clock']/180)), feature['ply']/256,
               math.log1p(feature['worldCount'])/math.log(262145), float(black)]
    numeric += [sum(c == piece for c in canonical(view))/8. for piece in ALPHABET]
    assert feature['opponentPolicy'] in OPPONENTS
    numeric += [float(feature['opponentPolicy'] == p) for p in OPPONENTS]
    numeric += [float(feature['complete']), float(feature['truncated']), len(boards)/256.,
                feature['roots']/32., entropy, max(policy.values(), default=0.)]
    home = '8' if black else '1'
    numeric += [float('e'+home+file+home in feature['legal']) for file in ('g', 'c')]
    numeric += [len(feature['legal'])/256.]
    numeric = np.array(numeric, dtype=np.float32)
    assert numeric.shape == (32,) and np.isfinite(numeric).all()
    return context, numeric, pieces, attributes, mask


def contracts():
    memory, last = advance_memory('?'*64, [-1]*64, ['?'*63+'q', 'K'+'?'*63], 0)
    assert memory[63] == 'q' and last[63] == 0 and memory[0] == 'K'
    white = '4k3/8/8/3pP3/8/8/8/4K2R w K d6 17 28'
    black = '4k2r/8/8/8/3Pp3/8/8/4K3 b k d3 17 28'
    a, aa = pack_fen(white, False); b, ba = pack_fen(black, True)
    assert np.array_equal(a, b) and np.array_equal(aa, ba)
    assert a[4] == PIECES.index('K') and a[7] == PIECES.index('R')
    assert aa.tolist() == [1, 44, 17]
    base = dict(side='white', view='K'+'?'*63, memory=memory, ages=[0]*63+[1],
                clock=180., ply=4, opponentPolicy='v5', searchValue=.2, worldCount=1,
                complete=True, truncated=False, roots=1, policy={'a1b1': 1.}, legal=['a1b1'], boards=[white])
    arrays = encode(base)
    assert arrays[0][14+ALPHABET.index('q'), 7, 7] == 1 and arrays[0][28, 7, 7] > 0
    assert arrays[4].sum() == 1 and not encode(dict(base, boards=[]))[4].any()
    for forbidden in ('trueBoard', 'outcome', 'seed', 'group', 'opponentMoves', 'selected', 'digest'):
        try: encode(dict(base, **{forbidden: 'forbidden'}))
        except AssertionError: pass
        else: raise AssertionError('Forbidden feature accepted: '+forbidden)
    return dict(passed=True, privateAllowlist=True, canonicalColors=True, explicitMissingBelief=True,
                remembersPastVisiblePieces=True, bannedFields=7)
