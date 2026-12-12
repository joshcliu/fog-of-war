"""Compare the released search's terminal boundary with actual arena endings.

No candidate edits, builds, Stockfish evaluations, policy replays or new games.
The frozen Mac native structural methods are checked against released source.
"""
import hashlib,json,random,re,sys,zipfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
SOURCE=ROOT/'.build/misty-macos-private-castling-v1/source'
sys.path[:0]=[str(ROOT/'.build/misty-macos-private-castling-v1/native'),str(SOURCE/'src'),str(ROOT/'vendor/mit-starter')]
import chess,fow_rust
from referee import FowBoard,outcome,position_key
from fow_chess.cfr.leaf_eval import king_capture_imminent
from collections import Counter
OUT=ROOT/'results/arena-fogitos-v3-monitor'

def method(source,name):
    match=re.search(r'(?m)^    fn '+name+r'\(',source)
    end=source.find('\n    fn ',match.end())
    return source[match.start():end]

def main():
    archive=ROOT/'dist/fogitos-v3.zip'
    with zipfile.ZipFile(archive) as z:
        rust=z.read('sources/misty/fow_rust/src/lib.rs').decode()
        checks={name:method(rust,name)==method((SOURCE/'fow_rust/src/lib.rs').read_text(),name)
            for name in ('add_root_from_fen','expand_node')}
        for file in ('rules.py','cfr/leaf_eval.py'):
            checks[file]=z.read('correctness/source/src/fow_chess/'+file)==(SOURCE/'src/fow_chess'/file).read_bytes()
    assert all(checks.values())
    selection=json.loads((OUT/'survey-selection-2026-11-05.json').read_text())
    rows=[]
    for g in selection['games']:
        if g['reason']!='King capturable':continue
        r=json.loads((OUT/'replays'/(g['id']+'.json')).read_text())
        b=FowBoard();rep=Counter({position_key(b):1})
        for f in r['frames'][1:-1]:
            b.push_uci(f['move']);rep[position_key(b)]+=1
        side=b.turn;move=chess.Move.from_uci(r['frames'][-1]['move'])
        assert outcome(b,rep) is None
        state=random.Random(71105501).getstate()[1]
        eng=fow_rust.EqEngine(list(state[:624]),state[624]);eng.set_private_castling(True)
        root=eng.add_root_from_fen(b.fen(en_passant='xfen'))
        children=eng.expand_node(root,side)
        chosen=next(c for c in children if (c[0],c[1],c[2])==(move.from_square,move.to_square,move.promotion or 0))
        b.push(move);rep[position_key(b)]+=1
        assert outcome(b,rep)==(g['result'],g['reason'])
        assert not eng.node_is_terminal(chosen[3])
        leaf=king_capture_imminent(b,side)
        assert leaf==-1.0
        rows.append(dict(game=g['id'],move=move.uci(),mover='white' if side else 'black',
            refereeTerminal=True,nativeChildTerminal=False,leafShimValue=leaf,
            hypotheticalNextActions=len(list(b.generate_pseudo_legal_moves()))))
    result=dict(sourceParity=checks,archiveSha256=hashlib.sha256(archive.read_bytes()).hexdigest(),
        nativeModule=str(fow_rust.fow_rust.__file__),cases=len(rows),casesWithTerminalFlagMismatch=len(rows),
        leafShimCorrectCases=len(rows),rows=rows,
        conclusion='The native tree permits expansion after an arena-terminal king exposure. The leaf shim already assigns -1 to these leaves; this audit does not prove wrong final values or quantify its contribution to arena losses. Complete tree terminal semantics remain different.',
        newGames=0,candidateChanged=False)
    (OUT/'survey-terminal-boundary-2026-11-05.json').write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='rows'},indent=2))
if __name__=='__main__':main()
