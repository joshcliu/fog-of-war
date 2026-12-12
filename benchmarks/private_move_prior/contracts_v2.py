"""Privacy, action semantics and grouping checks before historical fitting."""
import copy
import json
import subprocess
import numpy as np
import torch

from benchmarks.private_move_prior.inventory import grouped_split
from benchmarks.private_move_prior.prepare_v2 import private_transcript,encode_transcript,baseline
from research.move_prior.private import Stream,batch,encode
from research.move_prior.model import MovePrior


def run(binary, reference_binary):
    from referee import FowBoard,make_frame,observation,fow_moves
    import chess
    torch.set_num_threads(1); torch.manual_seed(83910000)
    board=FowBoard(); frames=[make_frame(board,[180,180])]
    for move in ['e2e4','a7a6','e4e5','d7d5','e5d6','c7d6','g1f3','g8f6']:
        assert move in [m.uci() for m in fow_moves(board)]
        board.push(chess.Move.from_uci(move));frames.append(make_frame(board,[180,180],move))
    replay=dict(frames=frames,result='*',reason='synthetic contract prefix')
    original=private_transcript(replay,True)
    modified=copy.deepcopy(replay);modified['result']='0-1';modified['reason']='mutated'
    for f in modified['frames']:
        f['board']='x'*64;f['black']='x'*64;f['clocks']=[0,0]
        if f['ply']%2==0 and f['ply']>0:f['move']='a1a1'
    assert original==private_transcript(modified,True)
    views,meta=encode_transcript(original,True)
    assert meta[2]['move']=='e5d6' and meta[2]['capture']
    assert 'e5d6' in views[2].moves
    priors=baseline(binary,views);assert len(priors)==len(views)
    features,actions,mask=batch(views)
    model=MovePrior().eval()
    with torch.no_grad():
        p=model(torch.from_numpy(features),torch.from_numpy(actions),torch.from_numpy(mask))
    assert torch.isfinite(p).all() and torch.allclose(p.sum(-1),torch.ones(len(views)),atol=1e-6)
    assert (p[~torch.from_numpy(mask)]==0).all()
    assert (p+1e-7>=.2*torch.from_numpy(mask)/torch.from_numpy(mask).sum(-1,keepdim=True)).all()
    # Permuting action order must permute the output, including padded actions.
    order=torch.arange(actions.shape[1]-1,-1,-1)
    with torch.no_grad():q=model(torch.from_numpy(features),torch.from_numpy(actions)[:,order],torch.from_numpy(mask)[:,order])
    assert torch.allclose(q,p[:,order],atol=1e-6)
    # Processing another batch must not create hidden recurrent memory.
    with torch.no_grad():again=model(torch.from_numpy(features),torch.from_numpy(actions),torch.from_numpy(mask))
    assert torch.equal(p,again)
    single_mask=torch.zeros_like(torch.from_numpy(mask));single_mask[:,0]=True
    with torch.no_grad():one=model(torch.from_numpy(features),torch.from_numpy(actions),single_mask)
    assert torch.equal(one[:,0],torch.ones(len(views))) and (one[:,1:]==0).all()
    caught=False
    try:model(torch.from_numpy(features),torch.from_numpy(actions),torch.zeros_like(single_mask))
    except ValueError:caught=True
    assert caught
    stale=Stream(True);stale.observe(frames[0]['white']);caught=False
    try:stale.observe(frames[1]['white'])
    except ValueError:caught=True
    assert caught
    # A transitive link across sources/held-out family must keep the entire
    # connected component out of training, not just a duplicate pair.
    records=[dict(id='a',family='timing',seed=1,transcriptSha256='x'),
             dict(id='b',family='guards',seed=1,transcriptSha256='y'),
             dict(id='c',family='opponents',seed=2,transcriptSha256='y'),
             dict(id='d',family='guards',seed=3,transcriptSha256='z')]
    assigned={r['id']:r for r in grouped_split(records)}
    assert len({assigned[k]['group'] for k in 'abc'})==1
    assert all(assigned[k]['split']=='test-family' for k in 'abc')
    assert assigned['d']['group']!=assigned['a']['group']
    # Black orientation is vertical/color canonicalization, including rights.
    white=Stream(True).observe(observation(FowBoard(),True))
    black_stream=Stream(False);black_stream.observe(observation(FowBoard(),False))
    black=black_stream.observe(observation(FowBoard(),False))
    assert np.array_equal(white.features,black.features)
    assert {tuple(a) for a in white.actions}=={tuple(a) for a in black.actions}
    from uniform_random import candidates
    fixtures=[]
    for fen in ['r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1',
                '7k/P7/8/8/8/8/8/7K w - - 0 1',
                'r6k/8/8/8/8/8/8/K7 w - - 0 1',
                '1r5k/8/8/8/8/8/8/K7 w - - 0 1']:
        full=FowBoard(fen);view=observation(full,True)
        rights=full.castling_rights & chess.BB_RANK_1
        visible,moves=candidates(view,True,rights)
        fixtures.append(encode(view,True,rights,moves,visible.fen(en_passant='fen')))
    assert {'e1g1','e1c1'}<=set(fixtures[0].moves)
    assert {m for m in fixtures[1].moves if m.startswith('a7a8')}=={'a7a8q','a7a8r','a7a8b','a7a8n'}
    fixture_priors=baseline(binary,fixtures)
    assert np.array_equal(fixtures[2].features,fixtures[3].features)
    assert fixtures[2].moves==fixtures[3].moves
    assert np.array_equal(fixture_priors[2],fixture_priors[3])
    # Hidden pawn blockers must not become phantom pushes in a visible-only FEN.
    blocked=[]; full_fens=[]
    for side in (True,False):
        for hidden in ('p','n','q'):
            fen=f'7k/8/8/{hidden}7/P7/8/8/7K w - - 0 1'
            full=FowBoard(fen)
            if not side: full=full.mirror()
            full_fens.append(full.fen(en_passant='fen'))
            view=observation(full,side); visible,moves=candidates(view,side,0)
            item=encode(view,side,0,moves,visible.fen(en_passant='fen'))
            assert ('a4a5' if side else 'a5a4') not in item.moves
            assert item.observation[chess.A5 if side else chess.A4]=='?'
            assert set(item.moves)=={m.uci() for m in fow_moves(full)}
            blocked.append(item)
    blocked_priors=baseline(binary,blocked)
    # Full worlds are used in synthetic parity tests only, never in export.
    original=subprocess.run([str(reference_binary)],input='\n'.join(full_fens)+'\n',
                            capture_output=True,text=True,check=True,timeout=10)
    references=[json.loads(line) for line in original.stdout.splitlines()]
    assert len(references)==len(blocked)
    for item,p,reference in zip(blocked,blocked_priors,references,strict=True):
        assert reference['observation']==item.observation
        ordered={m['uci']:m['probability'] for m in reference['moves']}
        assert set(ordered)==set(item.moves)
        assert np.array_equal(p,np.asarray([ordered[m] for m in item.moves]))
    for offset in (0,3):
        for i in (1,2):
            assert np.array_equal(blocked[offset].features,blocked[offset+i].features)
            assert np.array_equal(blocked_priors[offset],blocked_priors[offset+i])
    # Cross entropy must have a usable gradient through the full-support
    # mixture; no optimizer step or model selection is performed here.
    training_p=model(torch.from_numpy(features),torch.from_numpy(actions),torch.from_numpy(mask))
    labels=torch.tensor([r['label'] for r in meta])
    loss=-training_p[torch.arange(len(labels)),labels].log().mean()
    loss.backward()
    grads=[x.grad for x in model.parameters() if x.grad is not None]
    assert grads and all(torch.isfinite(g).all() for g in grads) and sum(g.abs().sum() for g in grads)>0
    # No optimization is performed by these contracts.
    return dict(passed=True,contracts=16,blockedPawnMask=True,nativeFullWorldParity=True,privateOnlyExport=True,enPassantLabel=True,
                actionPermutationEquivariant=True,noRecurrentMemory=True,groupTransitivity=True,
                blackCanonicalization=True,castlingAndPromotionActions=True,
                hiddenStateInvariant=True,finiteLearningGradient=True,
                modelUpdates=0,strengthEvidence=False)
