"""Hindsight ceiling for setting a king trap across two unchanged defender inputs."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

from benchmarks.v7_alias_attack.local_check import ROOT, compute_slot, digest, referee, write


ID = 'local-v7-concealed-two-move-sequences-2026-11-27-v1'
PLANS = ROOT/'benchmarks/plans'
SOURCE = ROOT/'results/local-v7-observation-equivalent-attacks-2026-11-27-v1/recorded-defenses.json'


def register():
    prior = json.loads(SOURCE.read_bytes())
    folder = ROOT/'results'/prior['source']
    release = digest(ROOT/'dist/fogitos-v7-tactical32.zip')
    assert json.loads((folder/'protocol.json').read_bytes())['release']==release
    pins = {str(p.relative_to(ROOT)):digest(p) for p in
            (Path(__file__).resolve(), SOURCE, folder/'protocol.json', ROOT/'vendor/mit-starter/referee.py')}
    cases = []
    for row in prior['games']:
        game = folder/'match'/row['id']
        spec = json.loads((game/'spec.json').read_bytes())
        assert spec['opponent']=='v7' and spec['arm']=='ordinary' and spec['color']==row['seat']
        replay = game/'replay.json.gz'
        assert digest(replay)==row['sha256']
        cases.append(dict(id=row['id'],source=str(replay.relative_to(ROOT)),seat=row['seat'],
                          prefix=len(spec['opening']),previousPoints=row['originalPoints'],
                          singleStepPlies=sorted(r['ply'] for r in row['hits'])))
        pins[str(replay.relative_to(ROOT))] = row['sha256']
        pins[str((game/'spec.json').relative_to(ROOT))] = digest(game/'spec.json')
    assert len(cases)==24
    write(PLANS/(ID+'.json'),dict(id=ID,output='results/'+ID,pins=pins,cases=cases,
          design='Retrospective census on the full previous single-move audit corpus, in the designated challenger seat after its assigned opening. At each prefix with two recorded future defender moves and four available plies, change the first challenger move, then enumerate all legal second moves. The defender must have precisely its recorded private observation after each of the first three half-moves, including the view after its own intervening move, and the same legal action set at each actual decision. Require a live game at all three intermediate states, checking threefold history, 50-move rule and king status. Keep both recorded defender replies fixed. Identify immediate king-capturable wins after the second reply. Exclude windows with a previous one-step win at either attacker decision or an actual king win already reached by four plies. Count all legal sequences in eligible windows, origin and game counts, original outcomes and additional maximum points beyond the original one-step audit on these recorded paths. Report examples where the first setup is necessary. Both our actions can use hindsight in this upper bound. Timed rivals can vary their response even on identical sights.',
          gate='Require four additional attainable game points across previously unsaved losing or drawing paths, beyond the single-step oracle, to pursue an exclusively concealed two-turn attack policy. Otherwise pursue plans allowing deliberate visible changes in the defender’s reply. No playing-strength claim or additional game batch. Separate local compute lock, no engine processes or new matches.'))


def successor(board, move):
    child = board.copy(stack=False)
    child.push(move)
    return child


def ongoing(board, prior, keys):
    # The starting history already includes the decision position.
    key = referee.position_key(board)
    return (prior[key]+keys.count(key)+1<3 and board.halfmove_clock<100
            and board.king(not board.turn) is not None
            and not board.is_attacked_by(board.turn,board.king(not board.turn))
            and any(board.generate_pseudo_legal_moves()))


def candidates(board, first_move, replay_moves, views, prior):
    defender = not board.turn
    actual = successor(board,first_move)
    first_menu = set(referee.fow_moves(actual))
    ordinary_middle = successor(actual,replay_moves[0])
    ordinary_last = successor(ordinary_middle,replay_moves[1])
    last_menu = set(referee.fow_moves(ordinary_last))
    verified = []
    first_count = 0
    for first in referee.fow_moves(board):
        if first==first_move:
            continue
        setup = successor(board,first)
        if referee.observation(setup,defender)!=views[0] or not ongoing(setup,prior,()):
            continue
        if set(referee.fow_moves(setup))!=first_menu:
            continue
        key1 = referee.position_key(setup)
        middle = successor(setup,replay_moves[0])
        if referee.observation(middle,defender)!=views[1] or not ongoing(middle,prior,(key1,)):
            continue
        first_count += 1
        keys = (key1,referee.position_key(middle))
        for second in referee.fow_moves(middle):
            last = successor(middle,second)
            if replay_moves[2] not in last.generate_pseudo_legal_moves():
                continue
            final = successor(last,replay_moves[2])
            king = final.king(defender)
            if king is None or not final.is_attacked_by(final.turn,king):
                continue
            if not ongoing(last,prior,keys) or referee.observation(last,defender)!=views[2]:
                continue
            if set(referee.fow_moves(last))==last_menu:
                verified.append((first.uci(),second.uci()))
    return first_count,verified


def examine(case):
    with gzip.open(ROOT/case['source'],'rt') as stream:
        game=json.load(stream)
    frames = game['frames']
    us = case['seat']=='white'
    defender = 'black' if us else 'white'
    board = referee.FowBoard()
    prior = Counter([referee.position_key(board)])
    eligible = ambiguous = 0
    outcomes = []
    one_steps = set(case['singleStepPlies'])
    for ply in range(1,len(frames)):
        move = board.parse_uci(frames[ply]['move'])
        if (board.turn==us and ply>case['prefix'] and ply+3<len(frames)
                and not (one_steps & {ply,ply+2})):
            moves = [referee.chess.Move.from_uci(frames[j]['move']) for j in range(ply+1,ply+4)]
            observed = successor(board,move)
            for m in moves:
                observed.push(m)
            if not observed.is_attacked_by(us,observed.king(not us)):
                eligible+=1
                count,plans = candidates(board,move,moves,[frames[j][defender] for j in range(ply,ply+3)],prior)
                ambiguous+=bool(count)
                if plans:
                    outcomes.append(dict(ply=ply,ordinary=[move.uci(),moves[1].uci()],
                              defender=[moves[0].uci(),moves[2].uci()],alternatives=plans))
        board.push(move)
        prior[referee.position_key(board)]+=1
    return dict(id=case['id'],seat=case['seat'],previousPoints=case['previousPoints'],
                singleStepWin=bool(one_steps),windows=eligible,firstHidden=ambiguous,hits=outcomes)


def run(plan):
    assert all(digest(ROOT/f)==h for f,h in plan['pins'].items())
    out=ROOT/plan['output']
    out.mkdir(exist_ok=False)
    rows=[]
    for case in plan['cases']:
        row=examine(case)
        write(out/(case['id']+'.json'),row)
        rows.append(row)
        print(len(rows),'of',len(plan['cases']),flush=True)
    extra=sum(1-r['previousPoints'] for r in rows if r['hits'] and not r['singleStepWin'])
    totals=dict(games=len(rows),windows=sum(r['windows'] for r in rows),
                matchingFirstSetup=sum(r['firstHidden'] for r in rows),winningWindows=sum(len(r['hits']) for r in rows),
                gamesWithSequence=sum(bool(r['hits']) for r in rows),extraPointsBeyondSingleStep=extra,qualifies=extra>=4)
    write(out/'result.json',dict(summary=totals,games=rows))


if __name__=='__main__':
    if sys.argv[1:]==['register']:
        register()
    else:
        plan=json.loads((PLANS/(ID+'.json')).read_bytes())
        with compute_slot(ID):
            run(plan)
