"""Seal the two-mode player's implied next-view support before joining real continuations."""
from collections import Counter,defaultdict
from pathlib import Path
import sys,json
ROOT=Path(__file__).resolve().parents[2]
sys.path[:0]=[str(ROOT),str(ROOT/'vendor/mit-starter')]
import chess
from referee import FowBoard,observation
from benchmarks.compute_slot import compute_slot
from benchmarks.submission_composition.study import read,save,sha
from benchmarks.full_menu_challenger.policy import best_move,common_menu,finish


def forecasts(fens,action,side):
    histories=Counter();actions=Counter();groups=defaultdict(list);term=0
    for fen in fens:
        b=FowBoard(fen)
        b.push(action)
        if finish(b,side) is not None:
            term+=1
            continue
        groups[observation(b,not side)].append(b)
    for worlds in groups.values():
        legal=common_menu(worlds)
        if not legal:continue
        base=worlds[0]
        taking=[m for m in legal if base.is_capture(m) or m.promotion]
        quiet=[m for m in legal if m not in taking]
        for pool in (taking,quiet):
            reply=best_move(worlds,pool or legal)
            for b in worlds:
                first=observation(b,side)
                actions[reply.uci()]+=.5/len(fens)
                b.push(reply)
                if finish(b,not side) is None:
                    histories[first+'|'+observation(b,side)]+=.5/len(fens)
                b.pop()
    return dict(histories=histories,actions=actions,terminalAfterFirst=term/len(fens))


if __name__=='__main__':
    with compute_slot('seal two-mode next-view coverage for prospective replay diagnostics'):
        p=read(ROOT/'benchmarks/plans/sketch5-full-menu-release-2026-11-17-v1.json')
        out=ROOT/'results/local-full-menu-observation-backup-2026-11-17-v1'
        ans={}
        for k,c in p['cases'].items():
            row=next(r for r in map(json.loads,(ROOT/c['sourceFolder']/'candidate.jsonl').read_text().splitlines()) if r['ply']==c['ply'])
            ans[k]=[forecasts(row['roots'],chess.Move.from_uci(a),c['side']=='white') for a in c['actions']]
        save(out/'mode-forecasts.json',ans)
        save(out/'mode-seal.json',dict(forecasts=sha(out/'mode-forecasts.json'),source=sha(Path(__file__))))
        print('Sealed both two-mode reply forecasts for all ten positions.')
