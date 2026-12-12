"""Post-decision audit only: referee truth never enters reconstruction."""
import hashlib
import json
from pathlib import Path
import sys

ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
from scripts.review_misty_v1_sixty import board_from_wire,piece_key


def main():
    out=ROOT/'results/macos-misty-checkpoint-replay-2026-11-03-v1'
    target=out/'post-decision-audit.json'
    assert not target.exists()
    plan=json.loads((out/'protocol.json').read_text())
    for name,sha in plan['expectedFilesSha256'].items():
        assert hashlib.sha256((ROOT/name).read_bytes()).hexdigest()==sha,name
    progress=json.loads((out/'progress.json').read_text());assert progress['status']=='completed'
    rows=[];counts={};max_turn=0.;max_ratio=0.;turns=0;empty=0
    for case in plan['cases']:
        folder=out/case['id']
        trace=[json.loads(x) for x in (folder/'turns.jsonl').read_text().splitlines()]
        for turn in trace:
            turns+=1;empty+=not turn['mainWorlds']
            for arm in turn['arms'].values():
                max_turn=max(max_turn,arm['simulatedTurnSeconds'])
                max_ratio=max(max_ratio,arm['simulatedTurnSeconds']/turn['allowance'])
                assert arm['simulatedTurnSeconds']<=turn['allowance']+.08
        # The inference file is sealed before this script opens full boards.
        witnesses=json.loads((folder/'witnesses.json').read_text())
        replay=json.loads((ROOT/case['replay']).read_text())
        for w in witnesses:
            frame=replay['frames'][w['ply']]
            actual=board_from_wire(frame['board'],case['color'])
            present=piece_key(actual) in {piece_key(chess.Board(f)) for f in w['fens']}
            table=w['riskCounts']
            actual_dangers={}
            for uci,pair in (table or {}).items():
                # King-capture geometry only. Frame does not encode EP/castling
                # rights; do not claim their full counterfactual legality here.
                move=chess.Move.from_uci(uci);after=actual.copy(stack=False)
                captures_king=after.piece_at(move.to_square)==chess.Piece(chess.KING,not after.turn)
                side=after.turn;after.push(move);king=after.king(side)
                actual_dangers[uci]=not captures_king and (king is None or bool(after.attackers(not side,king)))
            zero=[u for u,pair in (table or {}).items() if pair==[len(w['fens']),0]]
            emergency=w['emergencyMove']
            row=dict(case=case['id'],split=case['split'],ply=w['ply'],arm=w['arm'],
                worlds=w['worlds'],inspectedWorlds=len(w['fens']),actualPlacementPresent=present,
                origin=w['origin'],emergency=emergency,
                emergencyModeledKingLoss=(table or {}).get(emergency),
                emergencyActualKingDanger=actual_dangers.get(emergency),
                zeroModeledRiskActions=zero,
                zeroModeledRiskButActualDanger=[u for u in zero if actual_dangers[u]],
                actualSafeActions=[u for u,danger in actual_dangers.items() if not danger])
            rows.append(row)
    for arm in ('restart','persistent'):
        selected=[r for r in rows if r['arm']==arm]
        counts[arm]=dict(recoveredDecisions=len(selected),
            actualPlacementInInspectedRoots=sum(r['actualPlacementPresent'] for r in selected),
            decisionsWithZeroModeledRiskButActualDanger=sum(bool(r['zeroModeledRiskButActualDanger']) for r in selected),
            emergencyActuallyDangerous=sum(r['emergencyActualKingDanger'] is True for r in selected))
    result=dict(integrityPassed=True,turns=turns,emptyMainDecisions=empty,byArm=counts,
        maxSimulatedTurnSeconds=max_turn,maxBudgetFraction=max_ratio,
        peakSampledProcessRssBytes=max(a['peakRssBytes'] for a in progress['attempts']),
        rows=rows,strengthEvidence=False,refereeTruthUsedOnlyAfterSealedInference=True,
        limitations=['Truth checks only sampled up to64 witnesses, not every stored state.',
          'Placement match ignores hidden castling rights, EP and draw counters; not a full-state truth claim.',
          'Risk counts describe sampled witnesses, not calibrated probabilities.',
          'Fixed own actions; no claim of a saved game or strategy superiority.'])
    target.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps({k:v for k,v in result.items() if k!='rows'},indent=2))


if __name__=='__main__':main()
