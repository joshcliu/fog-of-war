"""On-policy parents and paired continuations; referee truth stays here."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2];sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
from benchmarks.private_checkpoint.study import read,save,sha
from benchmarks.stateful_actions.client import Actor

def alternative(reply):
    f=reply['fixed']
    if f is None:return None
    actions=set(f['values'])&set(f['policy'])&set(reply['state']['legal'])-{reply['move']}
    return min(actions,key=lambda m:(-f['policy'][m],-f['values'][m],m)) if actions else None

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--plan',type=Path,required=True);ap.add_argument('--output',type=Path,required=True)
    ap.add_argument('--index',type=int,required=True);ap.add_argument('--stage',choices=['parent','rollout'],required=True)
    ap.add_argument('--action',type=int);ap.add_argument('--repeat',type=int)
    a=ap.parse_args();plan=read(a.plan);case=plan['cases'][a.index]
    sys.path.append(str(ROOT/plan['payload']/'runtime/site-packages'))
    import chess
    from referee import FowBoard,fow_moves,observation,position_key,outcome,make_frame
    actors=[];frames=[];turns=[];qual=[];summary=None
    board=FowBoard();reps=Counter({position_key(board):1})
    def create(name,side):
        actor=Actor(plan,dict(side=side,seed=case['seeds'][int(side=='black')]),a.output/name)
        actors.append(actor);return actor
    def close(actor):actor.close();actors.remove(actor)
    def play(actor):
        row=actor.call(dict(op='play',iterations=128,seconds=20.))
        assert row['state']['observation']==observation(board,board.turn)
        assert row['state']['legal']==sorted(m.uci() for m in fow_moves(board))
        assert row['move'] in row['state']['legal']
        return row
    def push(action):
        assert outcome(board,reps) is None
        m=chess.Move.from_uci(action);assert m in fow_moves(board)
        board.push(m);reps[position_key(board)]+=1
        frame=make_frame(board,[180.,180.],action);frames.append(frame)
        with (a.output/'frames.jsonl').open('a') as f:f.write(json.dumps(frame)+'\n')
    def sync(pair):
        states=[]
        for actor,side in zip(pair,(True,False),strict=True):
            state=actor.call(dict(op='observe',observation=observation(board,side)))
            assert state['observation']==observation(board,side) and state['ply']==len(board.move_stack)
            assert state['complete'] and state['own'] is None
            states.append(state)
        return states
    try:
        if a.stage=='parent':
            pair=[create(side,side) for side in ('white','black')]
            states=[actor.call(dict(op='start',observation=observation(board,side))) for actor,side in zip(pair,(True,False),strict=True)]
            frames=[make_frame(board,[180.,180.])]
            while len(board.move_stack)<case['targetPly'] and outcome(board,reps) is None:
                index=int(not board.turn);reply=play(pair[index]);turns.append(dict(ply=len(board.move_stack),side=('white','black')[index],reply=reply))
                push(reply['move'])
                if outcome(board,reps) is None:states=sync(pair)
            terminal=outcome(board,reps)
            if terminal:
                summary=dict(passed=True,eligible=False,reason='Terminal before target',terminal=terminal)
            else:
                index=int(not board.turn);reply=play(pair[index]);alt=alternative(reply)
                turns.append(dict(ply=len(board.move_stack),side=('white','black')[index],reply=reply))
                if alt is None or any(s['worlds']==0 for s in states):
                    summary=dict(passed=True,eligible=False,reason='No searched alternative or empty private belief',parentReply=reply)
                else:
                    checkpoints=[actor.call(dict(op='checkpoint',folder=str(a.output/('checkpoint-'+side)))) for actor,side in zip(pair,('white','black'),strict=True)]
                    parent=dict(index=a.index,ply=len(board.move_stack),side=('white','black')[index],seeds=case['seeds'],
                        actions=[reply['move'],alt],reply=reply,checkpoints=checkpoints,
                        frames=frames,turns=turns,selector='highest solved probability, then historical value, then UCI',
                        refereeOnly=True,clocksArePlaceholders=True)
                    save(a.output/'parent.json',parent)
                    copies=[create('copy-'+side,side) for side in ('white','black')]
                    for k in range(2):
                        restored=copies[k].call(dict(op='restore',path=checkpoints[k]['checkpoint']['path']))
                        assert restored['state']==checkpoints[k]['state']
                        assert restored['restoration']['stateSha256']==checkpoints[k]['checkpoint']['sha256']
                    push(reply['move'])
                    for step in range(2):
                        if outcome(board,reps) is not None:break
                        assert sync(pair)==sync(copies),'Restored private observation state differs'
                        mover=int(not board.turn);original=play(pair[mover]);copy=play(copies[mover])
                        assert original['fixed']==copy['fixed'] and original['move']==copy['move']
                        assert original['state']==copy['state'] and original['uci']==copy['uci']
                        qual.append(dict(ply=len(board.move_stack),side=('white','black')[mover],move=original['move'],source=original['row']['source'],matched=True))
                        push(original['move'])
                    summary=dict(passed=True,eligible=True,parentSha256=sha(a.output/'parent.json'),
                        actions=parent['actions'],qualification=qual,terminalAfterQualification=outcome(board,reps))
        else:
            assert a.action in (0,1) and 0<=a.repeat<plan['repeats']
            parent_path=ROOT/plan['output']/f'parent-{a.index:02d}/parent.json';parent=read(parent_path)
            selection=read(ROOT/plan['output']/'selection.json')
            assert selection['parents'][str(a.index)]==sha(parent_path)
            for f in parent['frames'][1:]:
                m=chess.Move.from_uci(f['move']);assert m in fow_moves(board) and outcome(board,reps) is None
                board.push(m);reps[position_key(board)]+=1
                assert observation(board,True)==f['white'] and observation(board,False)==f['black']
            assert len(board.move_stack)==parent['ply']
            pair=[create(side,side) for side in ('white','black')]
            mover=int(not board.turn);action=parent['actions'][a.action];future_seed=case['rolloutSeeds'][a.repeat]
            for k,actor in enumerate(pair):
                expected=parent['checkpoints'][k]
                restored=actor.call(dict(op='restore',path=expected['checkpoint']['path']))
                assert restored['state']==expected['state']
                assert restored['restoration']['stateSha256']==expected['checkpoint']['sha256']
                intervention=actor.call(dict(op='branch',move=action if k==mover else None,seed=future_seed+k))
                assert intervention['before']==expected['state']
            frames=[make_frame(board,[180.,180.])];push(action)
            while outcome(board,reps) is None and len(board.move_stack)<plan['maximumAbsolutePly']:
                sync(pair);index=int(not board.turn);reply=play(pair[index])
                turns.append(dict(ply=len(board.move_stack),side=('white','black')[index],reply=reply));push(reply['move'])
            terminal=outcome(board,reps)
            summary=dict(passed=True,index=a.index,repeat=a.repeat,actionIndex=a.action,action=action,
                futureSeed=future_seed,result=terminal[0] if terminal else '*',reason=terminal[1] if terminal else 'Registered ply cap',
                censored=terminal is None,turns=turns,frames=frames,
                sourceCounts=dict(Counter(t['reply']['row']['source'] for t in turns)),
                preservedBothPrivateStates=True,strengthEvidence=False,competitiveClock=False)
        save(a.output/'result.json',summary)
    except BaseException as exc:save(a.output/'failure.json',dict(error=repr(exc)));raise
    finally:
        save(a.output/'partial.json',dict(frames=frames,turns=turns,qualification=qual,summary=summary))
        for actor in actors:actor.close()

if __name__=='__main__':main()
