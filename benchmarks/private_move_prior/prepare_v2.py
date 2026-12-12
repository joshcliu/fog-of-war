"""V2 export: preserve explicit visibility and legal actions in the native baseline."""
from collections import Counter
import json
from pathlib import Path
import subprocess

import chess
import numpy as np

from benchmarks.private_move_prior.inventory import ROOT, read, sha
from research.move_prior.private import Stream, batch


def private_transcript(replay, side):
    name = 'white' if side else 'black'
    frames = replay['frames']
    # Explicitly omit truth, outcome, clocks, opponent identity, opponent moves
    # and the terminal observation. Own labels are recorded after their query.
    return [dict(ply=i, observation=f[name],
                 ownMove=frames[i+1]['move'] if (i%2==0)==side else None)
            for i,f in enumerate(frames[:-1])]


def encode_transcript(transcript, side):
    stream = Stream(side); views, metadata = [], []
    for i, event in enumerate(transcript):
        if event['ply'] != i:
            raise ValueError('Noncontiguous private transcript')
        view = stream.observe(event['observation'])
        if view is None:
            if event['ownMove'] is not None:
                raise ValueError('Opponent action supplied as own input')
            continue
        move = event['ownMove']
        if move not in view.moves:
            raise ValueError('Recorded action is not privately legal')
        visible = chess.Board(view.private_fen)
        views.append(view)
        metadata.append(dict(ply=i, label=view.moves.index(move), move=move,
                             capture=visible.is_capture(chess.Move.from_uci(move))))
        stream.record(move)
    return views, metadata


def baseline(binary, views):
    proc = subprocess.run([str(binary)], input='\n'.join(v.private_fen+'\t'+v.observation+'\t'+' '.join(v.moves) for v in views)+'\n',
                          text=True,capture_output=True,check=True,timeout=60)
    if proc.stderr:
        raise ValueError('Unexpected native baseline diagnostics: '+proc.stderr[:200])
    rows = [json.loads(line) for line in proc.stdout.splitlines()]
    if len(rows) != len(views):
        raise ValueError('Native baseline omitted a query')
    probabilities = []
    for view, row in zip(views,rows,strict=True):
        if row['observation'] != view.observation:
            raise ValueError('Visible-only baseline reconstructed a different observation')
        moves = {m['uci']:m['probability'] for m in row['moves']}
        if set(moves) != set(view.moves) or len(moves)!=len(row['moves']):
            raise ValueError('Native baseline changed the private action set')
        p = np.asarray([moves[m] for m in view.moves],dtype=np.float64)
        if not np.isfinite(p).all() or abs(p.sum()-1)>1e-10 or (p < .2/len(p)-1e-12).any():
            raise ValueError('Invalid full-support baseline')
        probabilities.append(p)
    return probabilities


def referee_audit(replay, exported):
    """Full states are used only here, after private features have been sealed."""
    from referee import FowBoard,fow_moves,make_frame,observation,outcome,position_key
    board = FowBoard(); counts = Counter({position_key(board):1})
    indexes = {side:{m['ply']:(v,m) for v,m in zip(*exported[side],strict=True)} for side in (True,False)}
    for ply, frame in enumerate(replay['frames']):
        if make_frame(board,[0,0])['board'] != frame['board']:
            raise ValueError('Historical true-board transition mismatch')
        for side,name in [(True,'white'),(False,'black')]:
            if observation(board,side) != frame[name]:
                raise ValueError('Historical private observation mismatch')
        if ply == len(replay['frames'])-1:
            break
        view,meta = indexes[board.turn][ply]
        if set(view.moves) != {m.uci() for m in fow_moves(board)}:
            raise ValueError('Private legal actions disagree with referee')
        rank = 0 if board.turn else 7
        for channel,file in [(13,0),(14,7)]:
            known_right = bool(board.clean_castling_rights() & chess.BB_SQUARES[chess.square(file,rank)])
            if not (view.features[channel] == known_right).all():
                raise ValueError('Private castling rights disagree with known own history')
        move = chess.Move.from_uci(meta['move'])
        if bool(board.is_capture(move)) != bool(meta['capture']):
            raise ValueError('Private capture label disagrees with referee')
        if outcome(board,counts) is not None:
            raise ValueError('Replay continued after a terminal state')
        board.push(move); counts[position_key(board)] += 1
    terminal = outcome(board,counts)
    if terminal is None or terminal[0] != replay['result']:
        raise ValueError('Historical final result disagrees with referee')
    return dict(passed=True,decisions=len(replay['frames'])-1,
                privateActionsExact=True,privateViewsExact=True,captureLabelsExact=True)


def export_game(spec, binary, output):
    path = ROOT/spec['replay']
    if sha(path) != spec['replaySha256'] or sha(ROOT/spec['audit']) != spec['auditSha256']:
        raise ValueError('Historical evidence changed after split freeze')
    replay = read(path); exports = {}; records = []
    output.mkdir(exist_ok=False)
    for side,name in [(True,'white'),(False,'black')]:
        transcript = private_transcript(replay,side)
        (output/(name+'-private.json')).write_text(json.dumps(transcript,separators=(',',':'))+'\n')
        views, meta = encode_transcript(transcript,side)
        features,actions,mask = batch(views)
        priors = baseline(binary,views)
        padded = np.zeros(mask.shape,dtype=np.float64)
        for i,p in enumerate(priors):
            padded[i,:len(p)] = p
        np.savez_compressed(output/(name+'.npz'),features=features.astype(np.uint8),actions=actions,
                            mask=mask,baseline=padded,labels=np.asarray([m['label'] for m in meta]),
                            captures=np.asarray([m['capture'] for m in meta]),
                            plies=np.asarray([m['ply'] for m in meta]))
        records.append(dict(side=name,decisions=len(views),captures=sum(m['capture'] for m in meta),
                            file=name+'.npz',sha256=sha(output/(name+'.npz')),
                            privateSha256=sha(output/(name+'-private.json'))))
        exports[side] = (views,meta)
    # The features and baseline distributions already exist before this audit
    # opens full boards. No training has occurred, and no true FEN enters them.
    checked = referee_audit(replay,exports)
    record = dict(source=spec,roles=records,refereeAudit=checked,modelFitted=False)
    (output/'record.json').write_text(json.dumps(record,indent=2)+'\n')
    return record
