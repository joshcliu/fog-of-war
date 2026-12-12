"""A complete private-history lookup with a permanent handoff to normal Fogitos."""
from benchmarks.greek_gift_model.opening_book import OpeningBook
from benchmarks.public_policy.private_stream import Stream


def is_capture_or_promotion(view, move):
    def index(square):
        return ord(square[0])-ord('a')+8*(int(square[1])-1)
    start, end = index(move[:2]), index(move[2:4])
    return (len(move)==5 or view[end].isalpha()
            or (view[start].lower()=='p' and move[0]!=move[2]))


class ConnectedBook:
    def __init__(self, table, side, seed):
        self.history = OpeningBook(table, side, seed)
        self.stream = Stream(side)

    def propose(self, views, native, source):
        key = self.history.observe(views)
        for view in views:
            features = self.stream.observe(view, 180.)
        legal = set(features['legal'])
        if native not in legal:
            raise ValueError('Native move inconsistent with the private legal menu')
        entry = self.history.table.get(key)
        reason = 'handoff'
        chosen = native
        if self.history.active and entry is not None:
            choices = sorted(entry['moves'])
            if not set(choices)<=legal:
                raise ValueError('Book move inconsistent with private history')
            if source!='search' or is_capture_or_promotion(views[-1],native):
                reason = 'native tactic or incomplete search'
            else:
                reason = 'book'
                chosen = self.history.random.choices(choices,[entry['moves'][m] for m in choices])[0]
        else:
            self.history.active = False
        self.history.commit(chosen)
        self.stream.record(chosen)
        return chosen, dict(bookKey=key,bookNative=native,bookReason=reason)
