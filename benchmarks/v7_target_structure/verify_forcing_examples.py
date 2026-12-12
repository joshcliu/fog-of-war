"""Engineering cases from older bots, separate from the v7 research panel."""
from collections import Counter
from pathlib import Path

from benchmarks.v7_target_structure.forcing_material import certify, digest, material, OUT, read, ref, ROOT, write


def run():
    old = ROOT/'results/local-knight-fork-visibility-2026-11-15-v1'
    pins = read(old/'protocol.json')['pins']
    rows = []
    for group in read(old/'positions.json'):
        if not group['examples']: continue
        f = ROOT/group['game']['path']
        assert digest(f)==pins[str(f.relative_to(ROOT))]
        frames = read(f)['frames']
        for record in group['examples']:
            board = ref.FowBoard()
            prior = Counter([ref.position_key(board)])
            for frame in frames[1:record['ply']+1]:
                material.push(board,board.parse_uci(frame['move']),prior)
            assert frames[record['ply']+1]['move']==record['native']
            for action in record['eligible']:
                choice = board.parse_uci(action)
                board.push(choice)
                check = board.is_attacked_by(not board.turn,board.king(board.turn))
                board.pop()
                result = certify([(board,prior)],choice)
                rows.append(dict(file=str(f.relative_to(ROOT)),ply=record['ply'],action=action,
                    givesCheck=check,capture=board.is_capture(choice),
                    certificate={k:v for k,v in result.items() if k!='policy'} if result else None))
    out = dict(census=digest(old/'positions.json'),pins=digest(old/'protocol.json'),
        kernel=digest(Path(__file__).with_name('forcing_material.py')),reader=digest(Path(__file__)),
        origins=len({(r['file'],r['ply']) for r in rows}),options=len(rows),
        eligible=sum(r['givesCheck'] and not r['capture'] for r in rows),
        certified=sum(r['certificate'] is not None for r in rows),cases=rows)
    write(OUT.with_name(OUT.name+'-historical-fixtures.json'),out)
    print({k:out[k] for k in ('origins','options','eligible','certified')})


if __name__=='__main__':
    run()
