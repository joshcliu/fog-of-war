"""Recheck two illustrative private decisions at a second depth and across teams."""
from collections import Counter
from statistics import mean

import chess.engine
from benchmarks.greek_gift_model.opening_family_values import ENGINE, OUT, compute_slot, read, shared_menu_values, write

def review(row, examples, scores):
    menu = next(iter(scores.values())).keys()
    def select(records):
        tally = Counter(g["views"][row["turn"]-1] for g in records)
        return max(sorted(menu), key=lambda m: sum(n*scores[fen][m] for fen,n in tally.items()))
    def loss(game, move):
        values = scores[game["views"][row["turn"]-1]]
        return max(values.values())-values[move]
    shared = select(examples)
    team_moves = {team:select([g for g in examples if g["team"]!=team]) for team in {g["team"] for g in examples}}
    return dict(shared=shared, games=len(examples), teams=len(team_moves),
                boards=len({g["views"][row["turn"]-1].split()[0] for g in examples}),
                costCP=mean(loss(g,shared) for g in examples),
                otherTeamCostCP=mean(loss(g,team_moves[g["team"]]) for g in examples))

if __name__=="__main__":
    with compute_slot("check opening fog decisions across teams and depths"):
        games=read(OUT/"games.json")
        reports=[]
        with chess.engine.SimpleEngine.popen_uci(str(ENGINE)) as engine:
            engine.configure({"Threads":1,"Hash":16})
            for row in read(OUT/"result.json")["privateCosts"]:
                if (row["side"],row["turn"]) not in (("white",4),("black",5)): continue
                examples=[g for g in games if g["id"] in row["examples"] and g["cohort"]=="Greek Gift v30"]
                assert len(examples)==row["games"]
                _,deep=shared_menu_values(engine,row["worlds"],13)
                reports.append(dict(side=row["side"],turn=row["turn"],key=row["key"],
                                    depth11=review(row,examples,row["scores"]),depth13=review(row,examples,deep)))
        write(OUT/"depth-check.json",reports)

