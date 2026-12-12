"""Reproduce the sealed prefix test with a stack-preserving frame auditor."""
import gzip
import json
from pathlib import Path
import sys

from benchmarks.v6_live_forks.controller import replace
from benchmarks.v7_opening_best_response import certified_queen_prefix as parent


def main():
    old = json.loads(parent.PLAN.read_bytes())
    archived = {}
    for path in sorted(parent.OUT.glob('*/prefix.json.gz')):
        with gzip.open(path) as f:
            report = json.load(f)
        board = parent.referee.FowBoard()
        for i, row in enumerate(report['trace'],1):
            board.push(board.parse_uci(row['move']))
            frame = report['frames'][i]
            assert frame == parent.referee.make_frame(board,frame['clocks'],row['move'])
        archived[str(path.relative_to(parent.ROOT))] = parent.digest(path)
    assert len(archived)==4
    source_file = Path(parent.__file__).resolve()
    assert old['pins'][str(source_file.relative_to(parent.ROOT))]==parent.digest(source_file)
    # Execute the pinned harness with only the frame replay repaired. The
    # player and both seat controllers remain byte-identical.
    source = replace(source_file.read_text(),'    board=Line.start()\n    for i,row',
                     '    frame_board=referee.FowBoard()\n    board=Line.start()\n    for i,row')
    source = replace(source,"        assert g.frames[i+1]==referee.make_frame(board.board,clocks,row['move'])",
                     "        frame_board.push(frame_board.parse_uci(row['move']))\n"
                     "        assert g.frames[i+1]==referee.make_frame(frame_board,clocks,row['move'])")
    namespace = {'__name__':'queen_prefix_repaired','__file__':str(source_file)}
    exec(compile(source,str(source_file),'exec'),namespace)
    study = parent.ID.replace('-v2','-v3')
    plan = parent.PLAN.with_name(study+'.json')
    output = parent.OUT.with_name(study)
    namespace.update(ID=study,OUT=output,PLAN=plan)
    if sys.argv[1:]==['register']:
        pins=old['pins'] | archived
        for f in (parent.PLAN,Path(__file__).resolve()):
            pins[str(f.relative_to(parent.ROOT))]=parent.digest(f)
        parent.write(plan, old | dict(id=study,output=str(output.relative_to(parent.ROOT)),pins=pins,
                    seeds=[3441000001+2048*i for i in range(24)],fixtureSeed=3440800001,
                    orderSeed=3443809121,bootstrapSeed=3443907463,
                    repair='Previous study stopped on a replay frame assertion. Its geometry helper copied boards without preserving their move stacks, making regenerated ply numbers read one. All four old traces agree exactly with an independent stack-preserving referee replay. Preserve them separately. This fresh comparison uses the same certified player and gates.'))
    elif not sys.argv[1:]:
        with parent.compute_slot(study):
            namespace['run'](json.loads(plan.read_bytes()))
    else:
        raise SystemExit('use register or no arguments')


if __name__=='__main__':
    main()
