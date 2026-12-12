"""Separate player-private replay inputs from postdecision labels and referee grades."""
import argparse
from collections import Counter, defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tarfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT / 'vendor/mit-starter'))
import referee
import chess


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, obj):
    blob = json.dumps(obj, separators=(',', ':'), allow_nan=False).encode()
    if path.suffix == '.gz':
        blob = gzip.compress(blob, mtime=0)
    with path.open('xb') as stream:
        stream.write(blob)


def read_games(archives, sources):
    games = {}
    for path in archives:
        if digest(path) != sources[path.name]:
            raise ValueError('Unexpected archive hash')
        with tarfile.open(path) as bundle:
            for member in bundle:
                name = Path(member.name)
                if not member.isfile() or not name.name.endswith('.json.gz'):
                    continue
                arm, pair, seat = name.name.split('.')[0].split('-')
                opp = 'v10' if len(name.parts) == 1 else name.parts[0].split('-')[-1]
                if arm != 'A3' or opp not in ('v10', 'v9'):
                    continue
                key = '/'.join((arm, opp, pair, seat))
                if key in games: raise ValueError(key)
                games[key] = json.loads(gzip.decompress(bundle.extractfile(member).read()))
    return games


def prepare(games, prior):
    rows = []
    used = set()
    selected = [k for k, r in prior['positions'].items() if k in games and r['trueOracle'] and not r['allPrivate']]
    for key in sorted(selected, key=lambda k: (-len(games[k]['frames']), k)):
        _, opp, pair, seat = key.split('/')
        game = games[key]
        final = len(game['frames'])-1
        ply = final-3  # one own move before the losing decision at final-1
        if ply < 0 or ply % 2 != int(seat=='black'): raise ValueError(key)
        rows.append((key, ply, 'loss', key))
        wins = {'1/2-1/2', '1-0' if seat == 'white' else '0-1'}
        choices = [k for k,g in games.items() if k.split('/')[1]==opp and k.split('/')[3]==seat
                   and k.split('/')[2]!=pair and k not in used and g['result'] in wins and len(g['frames'])>ply+1]
        if choices:
            control = min(choices, key=lambda k: (abs(len(games[k]['frames'])-len(game['frames'])), k))
            used.add(control)
            rows.append((control, ply, 'control', key))
    return rows


def independent(roots, chosen, side):
    # Independent course board representation, alpha-numeric square coordinates and fog visibility.
    buckets = defaultdict(list)
    immediate = oracle = 0.
    def terminal(board, us):
        if board.king(not board.turn) is None or board.is_attacked_by(board.turn,board.king(not board.turn)):
            return float(board.turn != us)
        if board.halfmove_clock >= 100: return 0.
        if not any(board.pseudo_legal_moves): return float(board.turn == us)
        return None
    for fen in roots:
        board = referee.FowBoard(fen)
        board.push_uci(chosen)
        end = terminal(board,side)
        weight = 1./len(roots)
        if end is not None:
            immediate += weight*end
            continue
        first = referee.observation(board,side)
        replies = list(board.pseudo_legal_moves)
        for reply in replies:
            board.push(reply)
            w = weight/len(replies)
            end = terminal(board,side)
            if end is None:
                view = (first,referee.observation(board,side))
                safe = set()
                for m in list(board.pseudo_legal_moves):
                    board.push(m)
                    if not board.is_attacked_by(not side,board.king(side)):
                        safe.add(m.uci())
                    board.pop()
                if safe: buckets[view].append((safe,w))
                else: oracle += w
            else: oracle += w*end
            board.pop()
    oracle += immediate
    fog = oracle
    for group in buckets.values():
        weight = Counter()
        for safe,w in group:
            for m in safe: weight[m] += w
        fog += sum(w for _, w in group) - max(weight.values())
    return [immediate,oracle,fog]


def main():
    p = argparse.ArgumentParser()
    p.add_argument('probe',type=Path); p.add_argument('output',type=Path)
    p.add_argument('archive',nargs='+',type=Path)
    args=p.parse_args()
    prev=ROOT/'results/arena-route/rc13-private-escape-20261130-v1/decision.json.gz'
    prior=json.loads(gzip.decompress(prev.read_bytes()))
    games=read_games(args.archive,prior['inputs'])
    rows=prepare(games,prior)
    wire=[]; keys={}
    for key, ply, cohort, match in rows:
        ident=hashlib.sha256(f'{key}/{ply}'.encode()).hexdigest()[:16]
        if ident in keys:raise ValueError('duplicate case')
        keys[ident]=(key,ply,cohort,match)
        _,opp,pair,seat=key.split('/')
        frames=games[key]['frames']
        wire.append(f"{ident} {int(seat=='white')} {ply+1}")
        for i in range(ply+1):
            own=frames[i+1]['move'] if i<ply and i%2==int(seat=='black') else '-'
            wire.append(frames[i][seat]+' '+own)
    run=subprocess.run([args.probe],input='\n'.join(wire)+'\n',text=True,stdout=subprocess.PIPE,check=True)
    graded={}; stats=defaultdict(Counter); audit=[]
    for line in run.stdout.splitlines():
        r=json.loads(line); key,ply,cohort,match=keys[r['id']]
        if key in graded:raise ValueError('duplicate result')
        _,opp,_,seat=key.split('/')
        g=stats[opp+'/'+cohort];g['cases']+=1
        r.update(ply=ply,cohort=cohort,match=match)
        if r['served']:
            frames=games[key]['frames']; chosen=frames[ply+1]['move']; s=r['scores'][chosen]
            true_board=referee.FowBoard()
            for f in frames[1:ply+1]:true_board.push_uci(f['move'])
            if set(r['scores'])!={m.uci() for m in true_board.pseudo_legal_moves}:raise ValueError('bad menu')
            placements=[chess.Board(f).board_fen() for f in r['roots']]
            r.update(played=chosen,truePlacementInRoots=true_board.board_fen() in placements)
            r['alternatives']=[m for m,(imm,oracle,common) in r['scores'].items()
                if imm<=s[0]+1e-9 and s[2]-common>=.05-1e-9 and s[2]-s[1]-(common-oracle)>=.05-1e-9]
            g.update(served=1,opportunities=bool(r['alternatives']),truthInRoots=r['truePlacementInRoots'],
                     noPriorOverflow=r['overflows']==0)
        graded[key]=r
    if len(graded)!=len(rows):raise ValueError('missing case')
    for opp in ('v10','v9'):
        served=[(k,r) for k,r in graded.items() if k.split('/')[1]==opp and r['served']]
        if not served:continue
        k,r=min(served,key=lambda item:(len(item[1]['roots']),item[0]))
        score=independent(r['roots'],r['played'],k.endswith('white'))
        if max(abs(a-b) for a,b in zip(score,r['scores'][r['played']]))>1e-7:raise ValueError(('course disagreement',k,score,r['scores'][r['played']]))
        audit.append(dict(key=k,move=r['played'],roots=len(r['roots']),verified=score))
    def passes(opp,minimum):
        a,b=(stats[opp+'/'+name] for name in ('loss','control'))
        return a['served']*2>=a['cases'] and a['opportunities']>=minimum and b['served']>0 and a['opportunities']*b['served']>b['opportunities']*a['served']
    decision=dict(passed=passes('v10',4) and passes('v9',2),groups=stats,audits=audit,
                  sources={v.name:digest(v) for v in [prev,*args.archive,HERE/'protocol.json',HERE/'probe.cpp',Path(__file__),args.probe]},
                  unmatched={op:stats[op+'/loss']['cases']-stats[op+'/control']['cases'] for op in ('v10','v9')})
    save(args.output/'positions.json.gz',graded);save(args.output/'decision.json',decision)
    print(json.dumps(decision))
if __name__=='__main__': main()
