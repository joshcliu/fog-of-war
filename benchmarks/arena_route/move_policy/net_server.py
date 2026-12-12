#!/usr/bin/env python3
"""Scores opponent moves with a fitted network for belief_check's CHECK_NET (offline gate, not a worker part).

  python net_server.py MODEL.pt SOCKET [--device cuda:0] [--batch 64]

MODEL.pt is what net_fit.py --save wrote (the transformer or the small network, with its history length).
Listens on the unix socket SOCKET. A connection sends one request and reads one reply at a time:

  request  uint16 number of moves, uint16 ply, then the 67 bytes net_extract.cpp writes for a board (64 squares
           from the mover's side, the square the previous move landed on, the en-passant square, castling),
           16 bytes for the eight moves before (from and to, newest first, 255 unknown; the fitted history
           length decides how many are used), then 3 bytes a move (from, to, promotion) as net_extract.cpp
  reply    one float32 a move: the network's score of it

Requests waiting on different connections are scored in one batch. Stops when its socket file is removed.
"""
import argparse
import os
import queue
import socket
import struct
import sys
import threading

import numpy as np
import torch

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from net_fit2 import Attn, Mlp, STAGES
except ImportError:
    from net_fit import Attn, Mlp, STAGES

HEAD = 64 + 3 + 16


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('model')
    parser.add_argument('socket')
    parser.add_argument('--device', default='cuda:0')
    parser.add_argument('--batch', type=int, default=64)
    args = parser.parse_args()
    dev = torch.device(args.device)
    saved = torch.load(args.model, map_location=dev)
    fitted = saved['args']
    history = int(fitted['history'])
    marks_n = 2 + 2 * history
    net = (Attn(fitted['width'], fitted['layers'], 4, 64, marks_n, fitted['dropout']) if saved['arch'] == 'attn'
           else Mlp(fitted['hidden'], fitted['rank'], marks_n)).to(dev)
    net.load_state_dict(saved['net'])
    net.eval()
    promo = saved['promo'].to(dev).float()
    jobs = queue.Queue()
    served = [0, 0]

    def score(batch):
        raw = np.stack([np.frombuffer(item[2][:HEAD], dtype=np.uint8) for item in batch])
        rows = len(batch)
        codes = torch.from_numpy(raw[:, :64].astype(np.int64)).to(dev)
        marks = torch.zeros(rows, 64, marks_n, device=dev)
        spots = np.concatenate([raw[:, 64:66], raw[:, 67:67 + 2 * history]], 1)
        at_row, at_mark = np.nonzero(spots < 64)
        marks[torch.from_numpy(at_row).to(dev), torch.from_numpy(spots[at_row, at_mark].astype(np.int64)).to(dev),
              torch.from_numpy(at_mark).to(dev)] = 1.
        rights = torch.from_numpy(raw[:, 66].astype(np.int64)).to(dev)
        ply = torch.tensor([item[1] for item in batch], device=dev)
        context = torch.cat([torch.stack([(rights >> k) & 1 for k in range(4)], 1).float(),
                             torch.nn.functional.one_hot(torch.clamp(ply // 16, max=STAGES - 1), STAGES).float(),
                             (torch.clamp(ply, max=200) / 100.).float()[:, None]], 1)
        with torch.no_grad(), torch.autocast('cuda', dtype=torch.bfloat16, enabled=dev.type == 'cuda'):
            logits = net(codes, marks, context).float()
        for row, item in enumerate(batch):
            moves = np.frombuffer(item[2][HEAD:], dtype=np.uint8).reshape(-1, 3).astype(np.int64)
            flat = torch.from_numpy(moves[:, 0] * 64 + moves[:, 1]).to(dev)
            z = logits[row, flat] + promo[torch.from_numpy(moves[:, 2]).to(dev)]
            item[4] = z.cpu().numpy().astype('<f4').tobytes()
            item[3].set()
        served[0] += rows
        served[1] += 1

    def worker():
        while True:
            batch = [jobs.get()]
            try:
                while len(batch) < args.batch:
                    batch.append(jobs.get_nowait())
            except queue.Empty:
                pass
            try:
                score(batch)
            except Exception as error:                      # answer nothing; the readers close their connections
                print('scoring failed:', repr(error), file=sys.stderr, flush=True)
                for item in batch:
                    item[4] = b''
                    item[3].set()

    def reader(conn):
        stream = conn.makefile('rb')
        try:
            while True:
                head = stream.read(4)
                if len(head) < 4:
                    return
                count, ply = struct.unpack('<HH', head)
                body = stream.read(HEAD + 3 * count)
                if len(body) < HEAD + 3 * count:
                    return
                item = [count, ply, body, threading.Event(), None]
                jobs.put(item)
                item[3].wait()
                if not item[4]:
                    return
                conn.sendall(item[4])
        finally:
            conn.close()

    threading.Thread(target=worker, daemon=True).start()
    if os.path.exists(args.socket):
        os.unlink(args.socket)
    server = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    server.bind(args.socket)
    server.listen(256)
    server.settimeout(5.)
    print(f'serving {args.model} ({saved["arch"]}, history {history}) on {args.socket}', file=sys.stderr, flush=True)
    while os.path.exists(args.socket):
        try:
            conn, _ = server.accept()
        except socket.timeout:
            continue
        threading.Thread(target=reader, args=(conn,), daemon=True).start()
    print(f'socket removed; {served[0]} boards scored in {served[1]} batches', file=sys.stderr, flush=True)


if __name__ == '__main__':
    main()
