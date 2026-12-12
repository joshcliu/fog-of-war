"""Learn a single early move from past outcomes and test it across subsequent releases."""
from collections import Counter, defaultdict
from dataclasses import dataclass
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tarfile

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / 'vendor/mit-starter'))
import referee

BUILD = {'v11rc1-confirm':'RC1', 'v11rc2-confirm':'RC2', 'v11rc7-confirm':'RC7',
         'rc12':'RC12', 'attack-confirm':'A3'}
OPPONENT = {'v10':'fogitos-v10-rc19', 'v9':'fogitos-v9-rc3', 'v8':'fogitos-v8-rc2'}
CHECKPOINT = {'A3':'fogitos-v11-rc11', **{'RC'+str(i):'fogitos-v11-rc'+str(i) for i in [1,2,7,12]}}


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def save(path, value):
    with path.open('x') as f:
        json.dump(value, f, indent=2)
        f.write('\n')


@dataclass
class Game:
    build: str
    opponent: str
    pair: int
    color: str
    points: float
    decisions: list


def private_decisions(game, color, histories):
    board = referee.FowBoard()
    events = [color]
    decisions = []
    for ply, (before, after) in enumerate(zip(game['frames'], game['frames'][1:])):
        if len(decisions) == 4:
            break
        action = after['move']
        if any(referee.observation(board,c=='white') != before[c] for c in ('white','black')):
            raise ValueError(('bad private view', game['id'], ply))
        if action not in {str(m) for m in referee.fow_moves(board)}:
            raise ValueError(('bad move', game['id'], action))
        events.append('O '+before[color])
        if (board.turn and color=='white') or (not board.turn and color=='black'):
            key = hashlib.sha256('\n'.join(events).encode()).hexdigest()
            if histories.setdefault(key, list(events)) != events:
                raise ValueError('key collision')
            decisions.append((key,action))
            events.append('A '+action)
        board.push_uci(action)
    return decisions


def load(ledger, sources):
    slots = defaultdict(list)
    with tarfile.open(ledger) as tar:
        for m in tar:
            if not m.isfile():
                continue
            run = Path(m.name).parts[0]
            for line in tar.extractfile(m):
                r = json.loads(line)
                slots[run,r['arm'],r['pair'],r['color']].append(r)
    histories, games, issues = {}, [], Counter()
    ids, used = set(), set()
    for source in sources:
        with tarfile.open(source) as archive:
            for m in archive:
                path = Path(m.name)
                if not m.isfile() or not path.name.endswith('.json.gz'):
                    continue
                run = path.parts[0] if len(path.parts)>1 else 'attack-confirm-v10'
                build_id, opp = run.rsplit('-',1)
                build = BUILD[build_id]
                arm, pair, color = path.name.split('.')[0].split('-')
                if build=='A3' and arm!='A3':
                    continue
                slot = (run, arm, int(pair), color)
                if slot in used:
                    raise ValueError(('double input',slot))
                used.add(slot)
                rows = slots.get(slot, [])
                if len(rows)!=1:
                    issues[f'{build}/{opp} '+('repeated slot' if rows else 'missing ledger')] += 1
                    continue
                r = rows[0]
                if r.get('infra') or r['failedSide'] or r['reason'] not in {'King capturable','Threefold repetition','50-move rule','No legal moves','Move limit reached'}:
                    issues[f'{build}/{opp} non-board result'] += 1
                    continue
                g = json.loads(gzip.decompress(archive.extractfile(m).read()))
                diagnostics = {c:json.loads(v.splitlines()[0]) for c,v in g['privateDiagnostics'].items()}
                enemy = 'black' if color=='white' else 'white'
                score = 0.5 if g['result']=='1/2-1/2' else float((g['result']=='1-0')==(color=='white'))
                if (g['id'] in ids or g[color]!=arm or g['timeControl']!={'baseSeconds':180.,'incrementSeconds':2.}
                    or g['result']!=r['result'] or g['reason']!=r['reason'] or score!=r['points']
                    or diagnostics[color]['checkpoint']!=CHECKPOINT[build] or diagnostics[enemy]['checkpoint']!=OPPONENT[opp]
                    or diagnostics[color]['seed']!=r['candidateSeed'] or diagnostics[enemy]['seed']!=r['opponentSeed']):
                    raise ValueError(('provenance',slot,g['id']))
                ids.add(g['id'])
                games.append(Game(build,opp,int(pair),color,score,private_decisions(g,color,histories)))
    for slot in slots:
        if slot not in used and (not slot[0].startswith('attack-confirm') or slot[1]=='A3'):
            issues[f'{slot[0]} unavailable replay']+=1
    return games, histories, issues


def learn(games):
    evidence = defaultdict(lambda:defaultdict(lambda:defaultdict(Counter)))
    for g in games:
        if g.build in ('RC1','RC2'):
            for key, move in g.decisions:
                evidence[key][g.build+'/'+g.opponent][move][g.points] += 1
    book = {}
    for key, cells in evidence.items():
        accepted = []
        for action in sorted(set().union(*(row.keys() for row in cells.values()))):
            shifts = []
            for label, actions in cells.items():
                on = actions.get(action,Counter())
                off = sum((c for move,c in actions.items() if move!=action), Counter())
                if min(on.total(),off.total())<4:
                    continue
                def posterior(c):
                    n = c.total()
                    return np.array([(2+c[1.])/(4+n),(2+c[1.]+.5*c[.5])/(4+n)])
                shifts.append((label, posterior(on)-posterior(off)))
            labels = [s.split('/') for s,_ in shifts]
            if len(labels)<3 or len({s[0] for s in labels})<2 or len({s[1] for s in labels})<2:
                continue
            win, pts = np.mean([d for _,d in shifts], axis=0)
            if win>=.08 and pts>=.03:
                accepted.append((float(win),float(pts),action,len(labels)))
        if accepted:
            win,pts,action,n = min(accepted,key=lambda v:(-v[0],-v[1],v[2]))
            book[key] = dict(move=action,trainingWinDifference=win,trainingPointDifference=pts,cells=n)
    return book


def grade(games, book):
    groups = defaultdict(list)
    for g in games:
        for turn,(key,move) in enumerate(g.decisions,1):
            if key in book:
                groups[key].append((g,move,turn))
                break
    seeds = sorted({g.pair for g in games})
    indices = {s:i for i,s in enumerate(seeds)}
    count = np.zeros(len(seeds))
    for g in games:
        count[indices[g.pair]] += 1
    rng = np.random.default_rng(390241)
    copies = rng.multinomial(len(seeds), np.ones(len(seeds))/len(seeds), size=5000)
    copies = np.vstack([np.ones(len(seeds)),copies])
    games_in_sample = copies @ count
    numerator = np.zeros((len(copies),2))
    support, missing, report = 0, 0, {}
    for key, records in groups.items():
        cube = np.zeros((len(seeds),2,3))
        moves = defaultdict(Counter)
        for g,move,_ in records:
            on = int(move==book[key]['move'])
            cube[indices[g.pair],on] += [1,int(g.points==1),g.points]
            moves[move][g.points] += 1
        arms = cube.sum(axis=0)
        included = min(arms[:,0])>=3
        report[key] = dict(turn=records[0][2],color=records[0][0].color,include=bool(included),outcomes=moves)
        if not included:
            continue
        support += len(records)
        counts = (copies @ cube.reshape(len(seeds),-1)).reshape(-1,2,3)
        valid = np.all(counts[:,:,0]>0,axis=1)
        missing += int(np.sum(~valid[1:]))
        total = counts.sum(axis=1)
        numerator[valid] += (total[valid,0,None]*counts[valid,1,1:]/counts[valid,1,0,None]
                             -total[valid,1:])
    estimate = numerator / games_in_sample[:,None]
    interval = np.quantile(estimate[1:], [.025,.975], axis=0)
    return dict(games=len(games),seedPairs=len(seeds),eligible=sum(map(len,groups.values())),supported=support,
                win=float(estimate[0,0]),points=float(estimate[0,1]),paired95=interval.T.tolist(),
                missingArmBootstrapCells=missing,keys=report)


def main(ledger, archive, rc12, a3, field, dest):
    games, histories, issues = load(ledger,[archive,rc12,a3,field])
    book = learn(games)
    files = [ledger,archive,rc12,a3,field,Path(__file__),Path(__file__).with_name('protocol.json')]
    save(dest/'frozen-book.json',dict(actions=book,histories={k:histories[k] for k in book},
        fitGames=sum(g.build in ('RC1','RC2') for g in games),inputs={f.name:sha(f) for f in files}))
    grades = {}
    for build in ('RC7','RC12','A3'):
        grades[build]={op:grade([g for g in games if g.build==build and g.opponent==op],book) for op in OPPONENT}
    passed = all(panel['v10']['supported']>=30 and min(panel['v10']['win'],panel['v10']['points'])>0
                 for panel in grades.values())
    v10 = grades['A3']['v10']
    passed &= v10['win']>=.04 and v10['paired95'][0][0]>0
    passed &= all(grades['A3'][o]['supported']>=16 and grades['A3'][o]['points']>=0 for o in ('v9','v8'))
    save(dest/'decision.json',dict(passed=passed,grades=grades,quarantines=issues,bookKeys=len(book),
                                  frozenBookSHA=sha(dest/'frozen-book.json')))
    print(json.dumps(dict(passed=passed,bookKeys=len(book),quarantines=issues,grades={
        b:{o:{k:v[k] for k in ('games','eligible','supported','win','points','paired95')} for o,v in p.items()}
        for b,p in grades.items()})))


if __name__=='__main__':
    main(*map(Path,sys.argv[1:]))
