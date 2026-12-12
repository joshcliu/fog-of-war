"""Grade changed king-offer decisions from completed game blocks, after play."""
from collections import Counter
import gzip
import json
from pathlib import Path
from statistics import median
import sys

from benchmarks.v7_king_offers import study

referee = study.live.referee
read = lambda path: json.loads(path.read_bytes())


def grade_move(board, counts, name):
    after = board.copy(stack=False)
    after.push(after.parse_uci(name))
    repetitions = counts.copy()
    repetitions[referee.position_key(after)] += 1
    end = referee.outcome(after, repetitions)
    view = referee.observation(after, after.turn)
    menu = sorted(m.uci() for m in referee.fow_moves(after))
    cue = study.model.stimulus(referee.observation(board, after.turn), view, after.turn)
    fields = dict(move=name, end=end, offer=False)
    if cue is not None and end is None:
        capture, kind, visible, _ = cue
        assert capture.uci() in menu
        after.push(capture)
        guarded = after.is_attacked_by(after.turn, capture.to_square)
        after.pop()
        fields.update(offer=True, kingCapture=capture.uci(), guarded=guarded,
                      visibleGuard=visible, offeredPiece=study.model.KINDS[kind])
        assert not visible or guarded
    return fields, after, repetitions, (view, menu)


def audit(folder, seed, seat, arm):
    receipt = read(folder/'receipt.json')
    replay = folder/'game.json.gz'
    assert receipt['replay'] == study.native.digest(replay)
    assert (receipt['seed'], receipt['side'], receipt['arm']) == (seed, seat, arm)
    with gzip.open(replay, 'rt') as handle:
        game = json.load(handle)
    assert receipt['outcome'] == game['outcome']
    rows = []
    frames = game['frames']
    board = referee.FowBoard()
    counts = Counter([referee.position_key(board)])
    for i, turn in enumerate(game['trace']):
        name = turn['move']
        assert frames[i+1]['move'] == name and turn['side'] == ('white' if board.turn else 'black')
        if turn.get('offerStatus') == 'complete' and name != turn['offerNative']:
            assert arm == 'specialist' and turn['side'] == seat
            played, _, _, seen = grade_move(board, counts, name)
            native, alternative, reps, other_seen = grade_move(board, counts, turn['offerNative'])
            assert seen[0] == frames[i+1]['black' if board.turn else 'white']
            row = dict(ply=i+1, played=played, native=native, searchOfferMass=turn['offerSelectedMass'],
                       nativeProbability=turn['strategy'].get(name, 0.), sameDefenderInput=seen == other_seen)
            if i+2 < len(frames):
                reply = frames[i+2]['move']
                assert not played['end'] and reply in seen[1]
                row['reply'] = reply
                if played['offer']:
                    row['replyClass'] = ('king take' if reply == played['kingCapture'] else
                                         'other take' if reply[2:4] == played['kingCapture'][2:4] else 'decline')
                if not native['end'] and seen == other_seen:
                    alternative.push(alternative.parse_uci(reply))
                    reps[referee.position_key(alternative)] += 1
                    row['nativeEndIfSameReply'] = referee.outcome(alternative, reps)
            rows.append(row)
        board.push(board.parse_uci(name))
        counts[referee.position_key(board)] += 1
    assert receipt['switches'] == [dict(ply=r['ply'], native=r['native']['move'], move=r['played']['move'],
                                        gain=game['trace'][r['ply']-1]['offerGain']) for r in rows]
    return dict(seed=seed, seat=seat, arm=arm, points=receipt['points'], outcome=receipt['outcome'],
                receipt=study.native.digest(folder/'receipt.json'), replay=receipt['replay'], switches=rows)


def review(blocks):
    protocol = read(study.PLAN)
    frozen = read(study.OUT/'frozen.json')
    assert frozen['plan'] == study.native.digest(study.PLAN) and frozen['brain'] == study.native.digest(study.OUT/'brain')
    assert 1 <= blocks <= len(protocol['seeds'])
    games = [audit(study.OUT/f'{seed}-{side}-{arm}', seed, side, arm)
             for seed in protocol['seeds'][:blocks] for side in study.SIDES for arm in ('specialist','ordinary')]
    switches = [r for g in games for r in g['switches']]
    arms = {}
    for arm in ('specialist','ordinary'):
        group = [g for g in games if g['arm'] == arm]
        arms[arm] = dict(games=len(group), points=sum(g['points'] for g in group),
                         wdl=[sum(g['points']==v for g in group) for v in (1,.5,0)],
                         bySeat={side:sum(g['points'] for g in group if g['seat']==side) for side in study.SIDES},
                         forfeits=sum(bool(g['outcome']['failedSide']) for g in group))
    return dict(protocol=frozen['plan'], source=study.native.digest(Path(__file__)), blocks=blocks, arms=arms,
                switches=len(switches), switchedGames=sum(bool(g['switches']) for g in games),
                offeringPairs=dict(Counter(f"{int(r['native']['offer'])} to {int(r['played']['offer'])}" for r in switches)),
                actualResponses=dict(Counter(r['replyClass'] for r in switches if 'replyClass' in r)),
                guardedOffers=sum(r['played'].get('guarded',False) for r in switches),
                chosenOutsideNativeStrategy=sum(r['nativeProbability']==0 for r in switches),
                medianSelectedMass=median(r['searchOfferMass'] for r in switches) if switches else None,
                games=games)


if __name__ == '__main__':
    blocks = int(sys.argv[1])
    report = review(blocks)
    study.native.write(study.OUT/f'offer-replay-review-blocks-{blocks}.json', report)
    print(json.dumps({k:v for k,v in report.items() if k!='games'}, indent=2))
