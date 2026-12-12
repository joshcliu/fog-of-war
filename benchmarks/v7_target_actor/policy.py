"""A terminal-return policy on the focal player's legal search actions. Standard library only."""
import math
import random

DIM = 15


def distribution(menu, native, turn, white, weights):
    if len(weights) != DIM or not all(map(math.isfinite, weights)):
        raise ValueError("invalid target actor weights")
    if native not in menu or not all(len(x) == 7 and all(map(math.isfinite, x)) for x in menu.values()):
        raise ValueError("invalid search menu")
    # Preserve immediate wins certain under all sampled roots. Avoid certain losses when possible.
    wins = {m for m, x in menu.items() if x[6] >= 1.-1e-9}
    safe = {m for m, x in menu.items() if x[5] < 1.-1e-9}
    allowed = sorted(wins or safe or menu)
    top = set(sorted(allowed, key=lambda m: (-menu[m][0],m))[:4])
    top.update(sorted(allowed, key=lambda m: (-menu[m][1],m))[:4])
    base = {m: .01 / len(allowed) + (.19 / len(top) if m in top else 0.) for m in allowed}
    if native in allowed:
        base[native] += .80
    early = max(0., 1.-(turn-1)/24.)
    vectors, logits = {}, []
    for m in allowed:
        utility, cached, spread, hidden, capture, loss, win = menu[m]
        native_flag = float(m == native)
        x = [native_flag, max(-1.,min(1.,utility)), max(-1.,min(1.,cached)), spread,
             hidden, capture, loss, win, early*native_flag, early*hidden, early*capture,
             (1.-early)*spread, hidden*spread, float(white)*hidden, float(white)*native_flag]
        vectors[m] = x
        logits.append(math.log(base[m])+sum(a*b for a,b in zip(x, weights, strict=True)))
    offset = max(logits)
    ez = [math.exp(v-offset) for v in logits]
    total = sum(ez)
    return {m:v/total for m,v in zip(allowed,ez,strict=True)}, vectors


def act(menu, native, turn, white, weights, seed):
    probabilities, vectors = distribution(menu, native, turn, white, weights)
    # This stream never consumes a draw from v7's search or belief samplers.
    rng = random.Random(f'fogitos-target-v1/{seed}/{turn}/{int(white)}')
    move = rng.choices(list(probabilities), weights=list(probabilities.values()))[0]
    score = [v - sum(p*vectors[m][j] for m,p in probabilities.items())
             for j,v in enumerate(vectors[move])]
    return move, probabilities[move], score
