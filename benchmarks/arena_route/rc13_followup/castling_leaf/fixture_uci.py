#!/usr/bin/env python3
"""Controlled UCI dialogue for ambiguity checks, only used by the C++ fixture."""
import os
import sys
for raw in sys.stdin:
    command=raw.strip()
    if command=='uci':
        print('id name Stockfish 14\nuciok',flush=True)
    elif command=='isready':
        print('readyok',flush=True)
    elif command.startswith('go '):
        mode=os.environ['CASTLE_FIXTURE_REPLY']
        if mode!='no_score':print('info depth 0 score cp 0',flush=True)
        print('bestmove '+('e2e4' if mode=='ordinary_move' else '0000'),flush=True)
    elif command=='quit':
        break
