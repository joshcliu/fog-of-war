#!/usr/bin/env python3
"""Add the move counts of several opening books (files written by book_build) into one.

  python book_merge.py OUT.book IN.book[*WEIGHT] [IN.book[*WEIGHT] ...]

A view present in several books gets the sum of its counts; an integer WEIGHT multiplies a book's counts
first (default 1). Refuses to overwrite OUT.book.
"""
import collections
import os
import struct
import sys


def read(path):
    views = {}
    with open(path, 'rb') as f:
        (count,) = struct.unpack('<Q', f.read(8))
        for _ in range(count):
            key, total, moves = struct.unpack('<QII', f.read(16))
            pairs = struct.unpack(f'<{2 * moves}I', f.read(8 * moves))
            views[key] = dict(zip(pairs[0::2], pairs[1::2]))
            assert sum(views[key].values()) == total, path
        assert f.read(1) == b'', path
    return views


def main():
    out, sources = sys.argv[1], sys.argv[2:]
    if os.path.exists(out):
        sys.exit(f'{out} exists')
    merged = collections.defaultdict(collections.Counter)
    for source in sources:
        path, _, weight = source.partition('*')
        views = read(path)
        for key, moves in views.items():
            for code, n in moves.items():
                merged[key][code] += n * int(weight or 1)
        print(f'{path}: {len(views)} views', file=sys.stderr)
    with open(out, 'wb') as f:
        f.write(struct.pack('<Q', len(merged)))
        for key, moves in merged.items():
            f.write(struct.pack('<QII', key, sum(moves.values()), len(moves)))
            for code, n in sorted(moves.items()):
                f.write(struct.pack('<II', code, n))
    print(f'{out}: {len(merged)} views', file=sys.stderr)


if __name__ == '__main__':
    main()
