"""Private rollout policy for an opponent whose earlier private history is unknown."""
from benchmarks.public_prior.inference import Prior


class RolloutOpponent:
    def __init__(self, model_path):
        self.prior = Prior(model_path)

    def probabilities(self, view, legal, white, ply):
        """An opponent in a sampled board receives its own observation and legal menu.

        The frozen Current network expects clock, rights and previous-action channels.
        Unknown history channels use constant neutral placeholders. A right is marked
        only when the corresponding castle is available now. Age and memory channels
        are discarded by Current. The move descriptor gets EP only when the menu
        contains a pawn capture diagonally onto a visibly empty square.
        """
        rank = '1' if white else '8'
        king = 'K' if white else 'k'
        pawn = 'P' if white else 'p'
        def square(name):
            return ord(name[0])-97+8*(int(name[1])-1)
        rights = 0
        ep = None
        for move in legal:
            origin, target = move[:2], move[2:4]
            if view[square(origin)] == king and origin == 'e'+rank:
                if target in ('g'+rank, 'c'+rank):
                    rook = ('h' if target[0]=='g' else 'a') + rank
                    rights |= 1 << square(rook)
            if view[square(origin)] == pawn and origin[0]!=target[0] and view[square(target)]=='-':
                assert ep in (None, square(target))
                ep = square(target)
        features = dict(side='white' if white else 'black', view=view, previousView=None,
                        memory='?'*64, ages=[0]*64, rights=rights, ep=ep, lastOwnMove=None,
                        clock=180., ply=ply, legal=sorted(legal))
        return self.prior(features)
