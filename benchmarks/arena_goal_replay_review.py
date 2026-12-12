"""Review a bounded arena sample without invoking a bot or using truth for play."""
import argparse
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard, fow_moves, observation, outcome, position_key
from benchmarks.arena_v3_survey.analyze import decision_audit, material, quantiles


def read(path): return json.loads(path.read_text())
def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()


def review(directory):
    selection=read(directory/'replay-selection.json')
    protocol=read(directory/'collection-protocol.json')
    assert selection['protocolSha256']==sha(directory/'collection-protocol.json')
    assert protocol['leaderboardSha256']==sha(directory/'leaderboard.json')
    assert protocol['collectorSha256']==sha(ROOT/'benchmarks/arena_goal_sample.py')
    manifest=read(directory/'collection-complete.json')
    # stdout was still open when the collector made its receipt; its checksum
    # is not an immutable input. Every data and selection artifact is rehashed.
    for name,digest in manifest['files'].items():
        if not name.endswith('.log'): assert sha(ROOT/name)==digest,name
    records=[]; hashes={}; observations_checked=0
    for chosen in selection['selected']:
        gid=chosen['id']; color=chosen['color']; side=color=='white'; index=int(not side)
        meta=chosen['metadata']; replay_path=directory/'replays'/(gid+'.json')
        diagnostic_path=directory/'diagnostics'/(gid+'.json')
        replay=read(replay_path); diagnostic=read(diagnostic_path)
        assert replay['id']==gid and replay[color]==chosen['team']
        assert replay[color+'Version']==chosen['version']==meta[color+'Version']
        assert meta[color+'PlayerId']==chosen['teamId']
        assert replay['result']==meta['result'] and replay['reason']==meta['reason']
        assert replay['timeControl']==dict(baseSeconds=180.,incrementSeconds=2.)
        expected_score=float(replay['result']==('1-0' if side else '0-1'))
        assert (expected_score==1)==(chosen['outcome']=='win')
        frames=replay['frames']; board=FowBoard()
        repetitions=Counter({position_key(board):1}); boards=[]; decisions=[]; seconds=[]
        for ply,frame in enumerate(frames):
            assert frame['ply']==ply
            if ply:
                assert outcome(board,repetitions) is None,(gid,ply,'premature terminal')
                move=chess.Move.from_uci(frame['move'])
                assert move in fow_moves(board),(gid,ply,'move not legal')
                actor=int(not board.turn)
                assert abs(frame['clocks'][1-actor]-frames[ply-1]['clocks'][1-actor])<1e-5
                elapsed=frames[ply-1]['clocks'][actor]+2-frame['clocks'][actor]
                assert elapsed>=-1e-5 and frame['clocks'][actor]>0
                if board.turn==side:
                    row=decision_audit(board,frames[ply-1][color],move,side,ply-1)
                    row.update(seconds=elapsed,inputClock=frames[ply-1]['clocks'][index],
                        privateObservationSha256=hashlib.sha256(frames[ply-1][color].encode()).hexdigest())
                    decisions.append(row); seconds.append(elapsed)
                board.push(move); repetitions[position_key(board)]+=1
            assert frame['board']==''.join(board.piece_at(s).symbol() if board.piece_at(s) else '-' for s in range(64))
            for player,turn in [('white',True),('black',False)]:
                assert frame[player]==observation(board,turn),(gid,ply,player)
                observations_checked+=1
            boards.append(board.copy(stack=False))
        assert len(frames)-1==meta['plies']
        ending=outcome(board,repetitions)
        normal=ending is not None
        if normal: assert ending==(replay['result'],replay['reason'])
        else: assert diagnostic['reports'],(gid,'unexplained non-rule ending')
        losses=[]
        for row in decisions:
            ply=row['ply']
            if ply+2>=len(frames): continue
            reply=chess.Move.from_uci(frames[ply+2]['move'])
            victim=boards[ply+1].piece_at(reply.to_square)
            attacker=boards[ply+1].piece_at(reply.from_square)
            if victim and victim.color==side and victim.piece_type in (chess.KNIGHT,chess.BISHOP,chess.ROOK,chess.QUEEN):
                losses.append(dict(ply=ply,move=row['move'],reply=reply.uci(),victim=victim.symbol(),
                    opponentAt=chess.square_name(reply.from_square),
                    opponentVisibleBeforeOwnMove=row['privateObservation'][reply.from_square]==attacker.symbol(),
                    materialBefore=row['material'],materialAfterReply=material(boards[ply+2],side),
                    materialAfterNextOwnMove=material(boards[ply+3],side) if ply+3<len(boards) else None))
        final=decisions[-1]
        for attacker in final['attackersAfterMove']:
            square=chess.parse_square(attacker['square'])
            previously=[f['ply'] for f in frames[:final['ply']+1] if f[color][square]==attacker['piece']]
            attacker['lastObservedSamePieceTypeOnSquare']=max(previously) if previously else None
        known=[r for r in decisions if any(a['knownAttackBeforeMove'] for a in r['attackersAfterMove'])]
        records.append(dict(team=chosen['team'],version=chosen['version'],side=color,game=gid,
            outcome=chosen['outcome'],opponent=replay['black' if side else 'white'],
            opponentVersion=replay[('black' if side else 'white')+'Version'],
            link='https://www.mit.edu/~6.7980/fow/?tab=arena&game='+gid,
            plies=len(frames)-1,reason=replay['reason'],normalEnding=normal,
            finalClock=frames[-1]['clocks'][index],moveSeconds=quantiles(seconds),
            finalMaterial=material(board,side),firstSixDecisions=decisions[:6],lastSixDecisions=decisions[-6:],
            knownAttackAfterOwnMove=known,pieceLossWindows=losses,
            publicReports=diagnostic['reports'],publicWarnings=diagnostic.get('warnings',[]),
            protocolTruncated=diagnostic.get('protocol',{}).get('truncated')))
        for path in (replay_path,diagnostic_path):hashes[str(path.relative_to(ROOT))]=sha(path)
    for path in [directory/'replay-selection.json',directory/'collection-protocol.json',
                 directory/'leaderboard.json',Path(__file__),ROOT/'vendor/mit-starter/referee.py',
                 ROOT/'benchmarks/arena_v3_survey/analyze.py']:
        hashes[str(path.relative_to(ROOT))]=sha(path)
    return dict(checkedAt=datetime.now(timezone.utc).isoformat(),passedRulesAudit=True,
        selectedTeamGameObservations=len(records),privateObservationsChecked=observations_checked,
        missingCells=selection['missingCells'],games=records,evidenceHashes=hashes,engineCalls=0,
        limitations=['Outcome-stratified recent games describe examples, not rates or causal feature benefits.',
            'True-safe alternatives and material consequences use referee truth only after the recorded decision.',
            'Private views establish visibility, not the engine belief, sampled roots, fallback source or internal clock budget.',
            'Same piece type on a square is not a persistent piece identity.',
            'The collector stdout checksum is deliberately excluded because the stream was open when its receipt was written.'])


def main():
    p=argparse.ArgumentParser();p.add_argument('--directory',type=Path,required=True);p.add_argument('--output',type=Path,required=True)
    args=p.parse_args();report=review(args.directory.resolve())
    with args.output.open('x') as f:json.dump(report,f,indent=2);f.write('\n')
    for row in report['games']:
        last=row['lastSixDecisions'][-1]
        print(json.dumps(dict(team=row['team'],game=row['game'],side=row['side'],outcome=row['outcome'],
            plies=row['plies'],reason=row['reason'],knownAttackPlies=[x['ply'] for x in row['knownAttackAfterOwnMove']],
            lastMove=last['move'],trueSafeAtLast=len(last['trueSafeActions']),material=row['finalMaterial'],
            finalClock=row['finalClock'],reports=row['publicReports'])))


if __name__=='__main__':main()
