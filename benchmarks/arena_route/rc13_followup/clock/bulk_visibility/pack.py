"""Create disjoint public parity fixtures and player-private worker transcripts."""
import ast
import gzip
import hashlib
import io
import json
from pathlib import Path
import sys
import tarfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[4]
sys.path.insert(0, str(ROOT / 'vendor/mit-starter'))
import referee


FIXTURES = (
    "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1",       # both wings open
    "r3k2r/8/8/8/8/4r3/8/R3K2R w - - 0 1",         # no castling rights
    "r3k2r/8/8/8/8/5r2/8/R3K2R w KQkq - 0 1",      # attack on the path
    "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 1",            # en passant
    "4k3/8/8/8/2pP4/8/8/4K3 b - d3 0 1",
    "4r1k1/8/8/3pP3/8/8/8/4K3 w - d6 0 1",          # pinned pawn
    "3k4/8/8/P6p/p6P/8/8/3K4 w - - 0 1",            # file edges
    "1r2k2r/P5P1/8/8/8/8/p5p1/1R2K2R w - - 0 1",   # all promotion types
    "4k3/pp4pp/1n6/8/8/6N1/PP4PP/4K3 w - - 0 1",   # blocked doubles
    "4k3/8/8/8/3P4/2PBP3/3P4/4K3 w - - 0 1",         # friendly blockers
)


def packed(archive, output):
    protocol = json.loads((HERE / 'protocol.json').read_text())
    if hashlib.sha256(archive.read_bytes()).hexdigest() != protocol['replayArchive']:
        raise ValueError('Unverified archive')
    first = json.loads((ROOT / 'results/arena-route/sketch5/attack-confirm-v10/plan.json').read_text())['firstSeed']
    fixtures, cases, legal = [], [], {}
    def valid_frame(board, pair, frame=None):
        views = [referee.observation(board, side) for side in (True,False)]
        if frame and views != [frame['white'], frame['black']]:
            raise ValueError(('Archived observation mismatch',pair,frame['ply']))
        fixtures.append('\t'.join([str(pair),board.fen(en_passant='fen',promoted=True),*views]))
    for fen in FIXTURES:
        valid_frame(referee.FowBoard(fen),-1)
    with tarfile.open(archive) as source:
        for pair in range(36,48):
            target = (10,20,30)[(pair-36)%3]
            for color in ('white','black'):
                name = f'A3-{pair:03d}-{color}'
                raw = source.extractfile(name+'.json.gz').read()
                game = json.loads(gzip.decompress(raw))
                if game[color]!='A3' or game['timeControl']!={'baseSeconds':180,'incrementSeconds':2}:
                    raise ValueError(name)
                board=referee.FowBoard()
                frames=game['frames']
                turns=[]
                for ply,frame in enumerate(frames):
                    if ply:
                        board.push_uci(frame['move'])
                    valid_frame(board,pair,frame)
                    if ply+1==len(frames) or board.turn!=(color=='white') or len(turns)>=target:
                        continue
                    views=[f[color] for f in frames[max(0,ply-1):ply+1]]
                    last=len(turns)+1==target
                    turns.append(dict(views=views,forced='-' if last else frames[ply+1]['move'],
                                      bank=frame['clocks'][int(color=='black')]))
                    if last:
                        legal[name]=sorted(m.uci() for m in referee.fow_moves(board))
                cases.append(dict(id=name,pair=pair,color=color,target=target,seed=first+pair,
                                  turns=turns if len(turns)==target else []))
    files={n:(HERE/n).read_bytes() for n in ('protocol.json','vision.hpp','install.py','probe.cpp','run.py','worker.py','grade.py','pack.py')}
    files['positions.tsv.gz']=gzip.compress(('\n'.join(fixtures)+'\n').encode(),mtime=0)
    files['private.json.gz']=gzip.compress(json.dumps(cases).encode(),mtime=0)
    files['audit-legal.json']=json.dumps(legal).encode()
    for name,data in files.items():
        if name.endswith('.py'): ast.parse(data, filename=name)
    files['inputs.json']=json.dumps({n:hashlib.sha256(data).hexdigest() for n,data in sorted(files.items())}).encode()
    with output.open('xb') as f,tarfile.open(fileobj=f,mode='w:gz') as dest:
        for name,data in files.items():
            info=tarfile.TarInfo(name)
            info.size=len(data)
            dest.addfile(info,io.BytesIO(data))
    print(json.dumps(dict(parentBoards=len(fixtures), games=len(cases), eligible=sum(bool(c['turns']) for c in cases),
                          sha256=hashlib.sha256(output.read_bytes()).hexdigest())))


if __name__=='__main__':
    packed(*map(Path,sys.argv[1:]))
