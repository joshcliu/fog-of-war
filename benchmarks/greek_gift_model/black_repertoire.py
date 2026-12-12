"""Small observation-only opening policy. The live engine supplies its normal move first."""
from hashlib import sha256


def square(name):
    return ord(name[0]) - ord("a") + 8 * (int(name[1]) - 1)


class BlackRepertoire:
    def __init__(self, table):
        self.table = table
        self.history = sha256(b"black")
        self.turn = 0

    def propose(self, views, native, source):
        self.turn += 1
        for view in views:
            self.history.update(b"v" + view.encode("ascii"))
        key = self.history.hexdigest()
        entry = self.table.get(key)
        candidate = entry["move"] if entry else None
        start, end = square(native[:2]), square(native[2:4])
        view = views[-1]
        capture = view[end].isupper() or (view[start] == "p" and native[0] != native[2])
        if self.turn > 6 or not entry:
            reason = "outside-book"
        elif source != "search":
            reason = "unfinished-search"
        elif capture or len(native) == 5:
            reason = "native-tactic"
        else:
            reason = "book"
        return (candidate if reason == "book" else native), dict(
            openingKey=key, bookNative=native, bookCandidate=candidate, bookReason=reason)

    def record(self, accepted):
        self.history.update(b"m" + accepted.encode("ascii") + b"|")
