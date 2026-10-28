"""Round-capped training simulation; never counted as strength evidence."""
import argparse
from collections import Counter
import json
from pathlib import Path
import time
import chess
import torch
from .bridge import Bridge, native_command
from .policy import load_model
from referee import Bot,FowBoard,observation,fow_moves,outcome,position_key,make_frame


def play(model_path,seed,side,folder):
    folder.mkdir(parents=True,exist_ok=False)
    torch.set_num_threads(1);model=load_model(model_path)
    board=FowBoard();repetitions=Counter({position_key(board):1})
    clock=[180.,180.];color='white' if side else 'black'
    replay={'id':f'residual-train-{seed}-{color}','white':'residual' if side else 'incumbent-round32',
        'black':'incumbent-round32' if side else 'residual','result':'*','reason':'In progress',
        'frames':[make_frame(board,clock)],'trainingOnly':True,
        'timeControl':{'baseSeconds':180,'incrementSeconds':2,'virtualClockResetEachTurn':True}}
    candidate=opponent=None;started=time.monotonic()
    try:
        candidate=Bridge(model,seed,side,180,2,folder/'candidate',training=True)
        opponent=Bot(native_command(seed,folder/'opponent-metrics.jsonl',True),not side,180,2)
        for ply in range(201):
            terminal=outcome(board,repetitions)
            if terminal:
                replay.update(zip(('result','reason'),terminal));break
            if ply==200:
                replay.update(result='1/2-1/2',reason='Training 200-ply limit');break
            candidate.observe(observation(board,side));opponent.observe(observation(board,not side),ply)
            if board.turn==side:move,_=candidate.move(180)
            else:
                uci,_=opponent.move(180);move=chess.Move.from_uci(uci)
            if move not in fow_moves(board):raise ValueError('Illegal move at ply '+str(ply))
            board.push(move);repetitions[position_key(board)]+=1
            replay['frames'].append(make_frame(board,clock,move.uci()))
            if opponent.failure:raise RuntimeError('Opponent failure: '+opponent.failure)
        if replay['result']=='*':raise RuntimeError('Missing result')
    except BaseException as error:
        replay['failure']=repr(error);raise
    finally:
        try:
            if candidate is not None:candidate.close()
            if opponent is not None:
                opponent.close()
                if opponent.failure:replay['failure']=opponent.failure
        finally:
            replay['elapsedSeconds']=time.monotonic()-started
            (folder/'replay.json').write_text(json.dumps(replay)+'\n')
    if replay.get('failure'):raise RuntimeError(replay['failure'])


def main():
    p=argparse.ArgumentParser();p.add_argument('--model',type=Path,required=True)
    p.add_argument('--seed',type=int,required=True);p.add_argument('--color',choices=['white','black'],required=True)
    p.add_argument('--output',type=Path,required=True);a=p.parse_args()
    play(a.model,a.seed,a.color=='white',a.output)


if __name__=='__main__':main()
