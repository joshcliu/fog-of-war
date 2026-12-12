"""Descriptive signature, NOT recovered production policy telemetry."""
import json
from pathlib import Path
import sys
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard,fow_moves
OUT=ROOT/'results/arena-fogitos-v3-monitor'

def main():
    selected=json.loads((OUT/'survey-analysis-2026-11-05.json').read_text())
    rows=[]
    for g in selected['games']:
        r=json.loads((OUT/'replays'/(g['game']+'.json')).read_text())
        b=FowBoard();side=g['color']=='white';ix=0 if side else 1
        moves=[];run=0;longest=0
        for prev,f in zip(r['frames'],r['frames'][1:]):
            move=chess.Move.from_uci(f['move'])
            if b.turn==side:
                lex=min(fow_moves(b),key=lambda m:m.uci()).uci()
                equal=lex==move.uci()
                run=run+1 if equal else 0;longest=max(longest,run)
                sec=prev['clocks'][ix]+2-f['clocks'][ix]
                moves.append(dict(ply=prev['ply'],move=move.uci(),lexicographicFirst=lex,
                    matchesEmergencyAction=equal,seconds=sec,clock=prev['clocks'][ix]))
            b.push(move)
        rows.append(dict(game=g['game'],score=g['score'],color=g['color'],
            consecutiveMatchingTail=run,longestMatchingRun=longest,moves=moves))
    for row in rows:
        print(row['game'],row['score'],row['color'],'tail',row['consecutiveMatchingTail'],'longest',row['longestMatchingRun'])
    (OUT/'survey-emergency-signatures-2026-11-05.json').write_text(json.dumps(dict(
        limitation='Matching the emergency action and timing is suggestive, not proof of actual fallback or belief exhaustion; arena v3 did not export per-turn decision metrics.',games=rows),indent=2)+'\n')
if __name__=='__main__':main()
