"""Independent full-Torch p/q checks and private sampler mechanics."""
from collections import Counter
import math
import numpy as np
import torch,chess
from benchmarks.history_particles.contracts import record,complete
from benchmarks.history_particles.bridge_review import audit as ledger_audit,PythonBridge,FowBoard,position_key
from research.history_particles import Query
from research.history_particles_native import NativeHistorySampler
from research.history_bridge_surrogate import context,hypothesis,FLOOR
from research.history_spatial_surrogate import SpatialPotential as ContextPotential,SpatialHistorySampler as SurrogateHistorySampler


def semantic(value):
    value={k:v for k,v in value.items() if k not in ('elapsed','surrogate')}
    return value


def audit(private,export,model):
    result=ledger_audit(private,export,check_probabilities=False)
    query=Query.from_private(private);checker=PythonBridge(private);seen=set();checks=0
    for row in export['histories']:
        if row['pathId'] in seen:continue
        seen.add(row['pathId']);board=FowBoard();counts=Counter([position_key(board)]);log_q=0.
        for ply,action in enumerate(row['actions']):
            legal,choices=checker.choices(board,counts,ply);assert action in {c[0] for c in choices}
            if board.turn!=query.side:
                if ply+1==len(query.observations)-1:values=np.ones(len(choices))
                else:
                    codes=[];meta=[]
                    for _,child,c in choices:
                        x,z=hypothesis(child.fen(en_passant='fen',promoted=True),query.side,ply+1,
                            len(query.observations)-1,c[position_key(child)])
                        codes.append(x);meta.append(z)
                    with torch.inference_mode():
                        values=np.exp(model(torch.from_numpy(np.stack([context(query,ply+1)]*len(choices))),
                            torch.from_numpy(np.stack(codes)),torch.from_numpy(np.stack(meta))).double().numpy())
                chosen=next(i for i,c in enumerate(choices) if c[0]==action)
                log_q+=math.log(values[chosen]/sum(values));checks+=len(choices)
            board.push(chess.Move.from_uci(action));counts[position_key(board)]+=1
        assert abs(log_q-row['logProposal'])<1e-4,(log_q,row['logProposal'])
    return dict(**result,independentTorchProposalAudit=True,proposalActionsChecked=checks)


def run(seed,library):
    from benchmarks.history_particles.surrogate_data import parse_timestamp
    reference=parse_timestamp('2026-11-13T11:31:37.790089+00:00')
    assert parse_timestamp('2026-11-13T11:31:37.790089053+00:00')==reference
    assert parse_timestamp('2026-11-13T11:31:37.790089053Z')==reference
    assert parse_timestamp('2026-11-13T06:31:37.790089053-05:00')==reference
    assert abs(parse_timestamp('2026-11-13T11:31:37.790Z')-reference)<.0001
    torch.manual_seed(seed);model=ContextPotential().eval();rows=[]
    fixtures=[(False,['a2a3']),(True,['a2a3','b8c6','a3a4','c6b8']),
        (True,['e2e4','a7a6','e4e5','d7d5','e5d6'])]
    for index,(side,actions) in enumerate(fixtures):
        private=record(actions,side);query=Query.from_private(private)
        baseline=NativeHistorySampler(query,32,seed+index,library=library)
        disabled=SurrogateHistorySampler(query,32,seed+index,library=library)
        while baseline.state=='running':
            baseline.advance(60.,17);disabled.advance(60.,17)
            assert semantic(baseline.export())==semantic(disabled.export())
        for resample in (False,True):
            full=SurrogateHistorySampler(query,32,seed+index,library=library,model=model,resample=resample)
            value=complete(full);checked=audit(private,value,model)
            assert value['bridge']['mode']=='twisted' and value['bridge']['endpointPotential']==1.
            resumed=SurrogateHistorySampler(query,32,seed+index,library=library,model=model,resample=resample)
            before=semantic(resumed.export());resumed.advance(0.);assert before==semantic(resumed.export())
            assert semantic(value)==semantic(complete(resumed,7))
            rows.append(dict(fixture=index,resampled=resample,**checked))
    # The token decoder is checked independently against python-chess, both
    # perspectives, using every prefix of en-passant and castling fixtures.
    features=0
    for actions in [fixtures[2][1],['g1f3','a7a6','g2g3','a6a5','f1g2','b7b6','e1g1']]:
        board=FowBoard()
        for ply in range(len(actions)+1):
            for side in (True,False):
                codes,meta=hypothesis(board.fen(en_passant='fen',promoted=True),side,ply,len(actions),1)
                for square in range(64):
                    original=square if side else square^56;piece=board.piece_at(original)
                    expected=0 if piece is None else piece.piece_type+(0 if piece.color==side else 6)
                    assert codes[square]==expected
                assert meta[0]==float(board.turn==side);features+=1
            if ply<len(actions):board.push(chess.Move.from_uci(actions[ply]))
    return dict(passed=True,fixtures=rows,featurePositions=features,defaultOffIntermediateParity=True,
        resumption=True,positiveSupport=True,unchangedFinalTarget=True,privateInputBoundary=True)
