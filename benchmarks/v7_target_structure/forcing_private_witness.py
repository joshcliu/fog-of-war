"""Look for indistinguishable counterexamples to the older knight-fork fixture."""
from collections import Counter
from pathlib import Path

from benchmarks.v7_target_structure.forcing_material import OUT, ROOT, certify, digest, material, read, ref, write


def alternatives(board, prior, transcript, us, actions=()):
    if not transcript:
        yield board.copy(stack=False), prior.copy(), actions
        return
    sight,our_move = transcript[0]
    moves = ref.fow_moves(board)
    if board.turn==us:
        moves = [m for m in moves if m.uci()==our_move]
    elif our_move is not None:
        raise ValueError('opposing action supplied to enumerator')
    for m in moves:
        key = material.push(board,m,prior)
        try:
            if ref.outcome(board,prior) is None and ref.observation(board,us)==sight:
                yield from alternatives(board,prior,transcript[1:],us,actions+(m.uci(),))
        finally:
            material.pop(board,key,prior)


def run():
    cases = OUT.with_name(OUT.name+'-historical-fixtures.json')
    record, = [r for r in read(cases)['cases'] if r['certificate']]
    f = ROOT/record['file']
    frames = read(f)['frames']
    ply = record['ply']
    us = ply%2==0
    side = 'white' if us else 'black'
    transcript = [(frames[i][side],frames[i]['move'] if (i%2==1)==us else None) for i in range(ply-2,ply+1)]
    board = ref.FowBoard()
    prior = Counter([ref.position_key(board)])
    for frame in frames[1:ply-2]:
        material.push(board,board.parse_uci(frame['move']),prior)
    examples = {}
    checked = certified = actual_seen = 0
    actual = tuple(f['move'] for f in frames[ply-2:ply+1])
    positions = set()
    for endpoint,counts,line in alternatives(board,prior,transcript,us):
        checked += 1
        positions.add(ref.position_key(endpoint))
        setup = endpoint.parse_uci(record['action'])
        evidence = certify([(endpoint,counts)],setup)
        certified += bool(evidence)
        if line==actual:
            actual_seen += 1
            assert evidence and evidence['netFloor']==record['certificate']['netFloor']
        label = 'certified' if evidence else 'counterexample'
        if label not in examples or line==actual:
            examples[label] = dict(moves=line,fen=endpoint.fen(en_passant='fen'),netFloor=evidence['netFloor'] if evidence else None)
    assert actual_seen==1
    summary = dict(replay=digest(f),fixture=digest(cases),reader=digest(Path(__file__)),
                   kernel=read(cases)['kernel'],side=side,decision=ply//2+1,setup=record['action'],
                   conditionalPaths=checked,distinctRepetitionKeys=len(positions),certifiedPaths=certified,
                   counterexamplePaths=checked-certified,examples=examples,
                   interpretation='Start from the actual earlier board and private prefix. Enumerate two opponent moves separated by the recorded own move. Match every subsequent private sight exactly. A counterexample disproves certainty from the entire private transcript. Conditional path counts are neither the complete belief nor probabilities. This older-game fixture provides no v7 strength estimate.')
    write(OUT.with_name(OUT.name+'-private-witness.json'),summary)
    print({k:summary[k] for k in ('conditionalPaths','certifiedPaths','counterexamplePaths','examples')})


if __name__=='__main__':
    run()
