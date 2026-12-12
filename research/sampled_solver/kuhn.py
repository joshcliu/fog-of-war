"""Three-card, one-bet Kuhn poker; white moves first, usual +/-1 or +/-2 utility."""
from itertools import permutations


def tree():
    nodes = {}; roots = []
    def build(cards, history):
        n = len(nodes); nodes[n] = {}
        if history in ('pp', 'bb', 'pbb', 'bp', 'pbp'):
            if history == 'bp':
                value = 1.
            elif history == 'pbp':
                value = -1.
            else:
                value = (1 if cards[0] > cards[1] else -1) * (1 if history == 'pp' else 2)
            nodes[n] = dict(children=[], keys=[], probabilities=[], whiteValue=value)
        else:
            owner = history in ('', 'pb'); card = cards[0 if owner else 1]
            children = [build(cards, history + a) for a in ('p', 'b')]
            nodes[n] = dict(info=f'{int(owner)}:{card}:{history}', owner=owner,
                            keys=['p', 'b'], children=children, probabilities=[.5, .5], whiteValue=None)
        return n
    for cards in permutations(range(3), 2):
        roots.append(build(cards, ''))
    return dict(nodes=nodes, roots=roots, weights=[1/6] * 6)


def equilibrium(game):
    result = {}
    for info in game.infos:
        side, card, history = info.split(':'); card = int(card)
        if side == '1':
            bet = [1/3, 0., 1.][card] if history == '' else [0., 2/3, 1.][card]
        else:
            bet = [1/3, 0., 1.][card] if history == 'p' else [0., 1/3, 1.][card]
        result[info] = [1-bet, bet]
    return result
