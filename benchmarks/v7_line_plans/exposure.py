"""Postgame audit of captures revealed to the mover immediately after commitment."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

from benchmarks.v7_line_plans import study
from benchmarks.v7_target_structure.concealed_material import material_gain, ref


ID='local-v7-line-plan-piece-exposure-2026-11-27-v1'
PLAN=study.PLAN.with_name(ID+'.json')
OUT=study.OUT.with_name(ID)


def register():
    proof=study.OUT/'selection/00-white-pin-target/game.json.gz'
    files=(Path(__file__).resolve(),study.PLAN,Path(ref.__file__),
           study.ROOT/'benchmarks/v7_target_structure/concealed_material.py',proof)
    study.write(PLAN,dict(id=ID,pins={str(p.relative_to(study.ROOT)):study.digest(p) for p in files},
        motivation='Exploratory seed block zero: after 1.e4 d5 2.Bb5 c6, the White pin plan chose 8.Qxd3 rather than the native Nf4. The enemy bishop on g6 was first seen after committing the queen, then took it. Exclude the entire first seed block from the prospective totals. Study uses the already frozen game cohort without influencing plan selection.',
        analysis='On both sides of the preparation and pin policies, inspect every actual switch and grade both proposed moves on the same referee board. Enumerate legal replies capturing the piece just moved. Deduct material gained on the setup, and the best immediate material gain available to the attacking seat after the capture. Treat an immediate king win for the actor as a full refutation and ignore captures on terminal setup branches. Track net exposure of at least three to an enemy whose source was hidden to us before setup and visible immediately afterward. Save switches both introducing and avoiding such an exposure and whether the freely responding defender actually took. Report the model kernel separately from v7. These oracle labels diagnose risks; no alternative game outcome is inferred.',
        decision='If three fresh selection seed blocks under the unrestricted target contain more introduced than avoided exposures and at least two separate blocks have a realized capture of the newly exposed piece, measure whether the actor could anticipate them from its private roots in an independently registered test. Do not reroll or change the current plans.'))


def exposure(parent,counts,setup,side,sight):
    board=parent.copy(stack=False)
    move=board.parse_uci(setup)
    setup_gain=material_gain(board,move)
    board.push(move)
    prior=counts.copy()
    prior[ref.position_key(board)]+=1
    if ref.outcome(board,prior) or board.piece_type_at(move.to_square)==ref.chess.KING:
        return {}
    after=ref.observation(board,side)
    threats={}
    for reply in ref.fow_moves(board):
        if reply.to_square!=move.to_square or sight[reply.from_square]!='?' or after[reply.from_square]=='?':
            continue
        gain=material_gain(board,reply)-setup_gain
        if gain<3:
            continue
        board.push(reply)
        key=ref.position_key(board)
        prior[key]+=1
        try:
            if ref.outcome(board,prior):
                continue
            # Allow even a geographically unrelated recapture. This is a conservative
            # screen for a material concession on the first two subsequent plies.
            gain-=max(material_gain(board,m) for m in ref.fow_moves(board))
            if gain>=3:
                threats[reply.uci()]=gain
        finally:
            prior[key]-=1
            board.pop()
    return threats


def inspect(folder):
    receipt=study.read(folder/'receipt.json')
    with gzip.open(folder/'game.json.gz','rt') as f:
        game=json.load(f)
    board=ref.FowBoard()
    counts=Counter([ref.position_key(board)])
    frames=game['frames']
    rows=[]
    for i,turn in enumerate(game['trace']):
        side=board.turn
        chosen=turn['move']
        native=turn.get('lineNative',chosen)
        sight=frames[i]['white' if side else 'black']
        if chosen!=native:
            assert side==(receipt['side']==0) and sight==ref.observation(board,side)
            picked=exposure(board,counts,chosen,side,sight)
            ordinary=exposure(board,counts,native,side,sight)
            reply=frames[i+2]['move'] if i+2<len(frames) else None
            rows.append(dict(ply=i+1,chosen=chosen,native=native,chosenExposure=picked,
                             nativeExposure=ordinary,actualReply=reply,realized=reply in picked,
                             introduced=bool(picked) and not ordinary,avoided=bool(ordinary) and not picked))
        board.push(board.parse_uci(chosen))
        counts[ref.position_key(board)]+=1
    assert len(rows)==receipt['switches'] and ref.outcome(board,counts)==(game['outcome']['result'],game['outcome']['reason'])
    return dict(game=folder.name,block=receipt['block'],side=receipt['side'],kernel=receipt['kernel'],
                mode=receipt['plan'],replay=study.digest(folder/'game.json.gz'),switches=rows)


def run(plan,example):
    assert all(study.digest(study.ROOT/k)==v for k,v in plan['pins'].items())
    if example:
        OUT.mkdir(exist_ok=True)
        row=inspect(study.OUT/'selection/00-white-pin-target')
        study.write(OUT/'development.json',row)
        return
    p=study.read(study.PLAN)
    folders=[study.OUT/'selection'/f'{i:02d}-{side}-{mode}-{kernel}' for i in range(1,len(p['selection']))
             for side in study.SIDES for mode in ('pin','prepare') for kernel in study.KERNELS]
    if not all((folder/'receipt.json').is_file() for folder in folders):
        raise SystemExit('Full selection panel is still pending.')
    rows=[inspect(folder) for folder in folders]
    summary={}
    for kernel in study.KERNELS:
        games=[g for g in rows if g['kernel']==kernel]
        switches=[s for g in games for s in g['switches']]
        by_block=Counter()
        realized=set()
        for g in games:
            for s in g['switches']:
                by_block[g['block']]+=int(s['introduced'])-int(s['avoided'])
                if s['introduced'] and s['realized']:
                    realized.add(g['block'])
        summary[kernel]=dict(games=len(games),switches=len(switches),
                introduced=sum(s['introduced'] for s in switches),avoided=sum(s['avoided'] for s in switches),
                netPositiveBlocks=sorted(k for k,n in by_block.items() if n>0),realizedIntroductions=sorted(realized))
    target=summary['target']
    OUT.mkdir(exist_ok=True)
    study.write(OUT/'result.json',dict(protocol=study.digest(PLAN),games=rows,summary=summary,
        qualifies=len(target['netPositiveBlocks'])>=3 and len(target['realizedIntroductions'])>=2))


if __name__=='__main__':
    if sys.argv[1:]==['register']:
        register()
    elif sys.argv[1:]==['example']:
        run(study.read(PLAN),True)
    elif not sys.argv[1:]:
        with study.compute_slot(ID):
            run(study.read(PLAN),False)
    else:
        raise SystemExit('use register, example or no arguments')
