"""Find every privately supported quiet forcing move in the old 34.Nf6 fixture."""
from collections import Counter
import json
from pathlib import Path
import sys

from benchmarks.v7_line_plans import private_exchange as history
from benchmarks.v7_target_structure.forcing_material import OUT, ROOT, certify, digest, read, ref, write

PLAN = ROOT/'benchmarks/plans/local-v7-forcing-private-case-2026-11-27-v1.json'
FIXTURES = OUT.with_name(OUT.name+'-historical-fixtures.json')
REPORT = OUT.with_name(OUT.name+'-full-private-case.json')


def register():
    chosen, = [r for r in read(FIXTURES)['cases'] if r['certificate']]
    replay=ROOT/chosen['file']
    files=[FIXTURES,replay,replay.with_name('candidate.jsonl'),Path(__file__),
           Path(history.__file__),Path(sys.modules[certify.__module__].__file__),
           Path(history.private_turns.__code__.co_filename),Path(sys.modules[history.NativeBelief.__module__].__file__),
           history.LIBRARY,Path(ref.__file__)]
    write(PLAN,dict(pins={str(f.relative_to(ROOT)):digest(f) for f in files},fixture=chosen,
        question='Does the missed fork in this deliberately selected older loss survive the entire acting seat belief? Reconstruct from its own observations/moves and enumerate all legal quiet actions before reading the actual board. Count supporting boards and test whether one common continuation works on all of them. Separate equal board counts from likelihoods. Full prior keys may be discarded after an irreversible move; if any halfmove clock is positive report unknown historical repetition and withhold any all-world certificate. Compare all recorded belief sizes and verify true state containment only after sealing the private result. This is a diagnostic fixture, independent of the v7 archive panel.'))


def solve(private):
    sizes,boards,sha=history.support('white',private)
    actions=sorted(m.uci() for m in ref.fow_moves(boards[0]) if not boards[0].is_capture(m) and not m.promotion)
    assert all(set(actions)=={m.uci() for m in ref.fow_moves(b) if not b.is_capture(m) and not m.promotion} for b in boards)
    counts=Counter(b.halfmove_clock for b in boards)
    worlds=[(b,Counter([ref.position_key(b)])) for b in boards]
    grants={}
    for action in actions:
        m=ref.chess.Move.from_uci(action)
        successes=[certify([world],m) for world in worlds]
        valid=[i for i,r in enumerate(successes) if r]
        if not valid: continue
        joint=certify(worlds,m) if len(valid)==len(worlds) and set(counts)=={0} else None
        grants[action]=dict(singleBoardPasses=len(valid),floors=dict(Counter(successes[i]['netFloor'] for i in valid)),
            wholeBelief=bool(joint),commonNetFloor=joint['netFloor'] if joint else None,
            conditionalPlan=[dict(views=list(k),action=v) for k,v in sorted(joint['policy'].items())] if joint else None)
    return boards,dict(worlds=len(boards),sizes=sizes,sha256=sha,halfmoveClocks=counts,quietCandidates=len(actions),moves=grants)


def run():
    p=read(PLAN)
    assert all(digest(ROOT/k)==v for k,v in p['pins'].items())
    r=p['fixture']
    path=ROOT/r['file']
    frames=read(path)['frames']
    assert r['ply']%2==0
    private=[(prev,views) for _,prev,views,_ in history.private_turns(frames,'white',r['ply']//2+1)]
    boards,decision=solve(private)
    out=REPORT.with_name(REPORT.stem+'-decisions.json')
    write(out,decision)
    audit=[json.loads(line) for line in path.with_name('candidate.jsonl').read_text().splitlines()][:len(private)]
    assert decision['sizes']==[r['currentWorlds'] for r in audit] and all(not r['truncated'] for r in audit)
    actual=ref.FowBoard()
    for frame in frames[1:r['ply']+1]: actual.push(actual.parse_uci(frame['move']))
    assert any(b.fen(en_passant='fen',promoted=True)==actual.fen(en_passant='fen',promoted=True) for b in boards)
    report=dict(protocol=digest(PLAN),privateDecision=digest(out),allSizesVerified=True,trueBoardPresent=True,
        original=audit[-1]['move'],worlds=decision['worlds'],quietMoves=decision['quietCandidates'],
        verifiedWorldsByMove={m:v['singleBoardPasses'] for m,v in decision['moves'].items()},
        commonCertificate=[m for m,v in decision['moves'].items() if v['wholeBelief']])
    write(REPORT,report)
    print(report)


if __name__=='__main__':
    if sys.argv[1:]==['register']: register()
    elif not sys.argv[1:]: run()
    else: raise SystemExit('use register or no arguments')
