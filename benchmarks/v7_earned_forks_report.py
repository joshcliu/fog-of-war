"""Render the validated per-decision table for the changed-move fork study."""
from pathlib import Path
import json
import sys


def render(source,review):
    p=json.loads((source/"protocol.json").read_bytes())
    r=json.loads((source/"result.json").read_bytes())
    a=json.loads(review.read_bytes())
    assert a["terminalReplays"]==r["games"]==208
    full=r["allStreams"]
    first=r["firstStream"]
    totals=full["transitions"]
    rows=[
        "# Did directed search save games when it changed the move?",
        "",
        f"Across the 26 decisions, the original moves earned {full['original']:g}/104 and the changed moves earned {full['changed']:g}/104. Each decision was played four times per move. The average change in points was {100*full['averageGain']:+.1f} percentage points, with an opening-clustered 95% interval of {100*full['interval'][0]:+.1f} to {100*full['interval'][1]:+.1f}.",
        "",
        "| Original move outcome | Changed move wins | Changed move draws | Changed move loses |",
        "| --- | ---: | ---: | ---: |"]
    for label,k in (("Win","W"),("Draw","D"),("Loss","L")):
        rows.append("| "+label+" | "+" | ".join(str(totals.get(k+" to "+v,0)) for v in ("W","D","L"))+" |")
    rows.extend(["",
        f"On the first preregistered stream alone, original moves scored {first['original']:g}/26 and changed moves {first['changed']:g}/26. {first['transitions'].get('L to W',0)} losses became wins and {first['transitions'].get('W to L',0)} wins became losses. Over all four streams, the changed move earned more points in {r['decisionCounts']['better']} positions, the same in {r['decisionCounts']['tied']}, and fewer in {r['decisionCounts']['worse']}. Forfeits across both arms totaled {len(r['forfeits'])}.",
        "",
        "Both branches paid the original recorded time for the decision. The candidate continued with the faster updater, 128 fresh boards on carry and directed reply search. Its opponent used submitted v7. Each pair started with the archived board, both private observation histories, repetition counts and clock banks. The runner verified historical belief counts and restored the candidate's recorded search-credit balance. It cloned both rebuilt search trees, model states and reserve pools before committing either action. The historical in-memory trees were unavailable. Timed search and future play can vary across streams. Several source games contributed more than one fork, so the transitions cannot be added up as distinct historical games saved.",
        "",
        "## All 26 switches",
        "",
        "Each two-letter outcome is from the side making the switch. For example, L/W is a loss with the original move and a win with the changed move. Columns follow the four preregistered future streams in order. Opening seeds and colors identify the original games.",
        "",
        "| Opening seed | Side | Move | Original | Changed | Old points / 4 | New points / 4 | Paired outcomes |",
        "| --- | --- | ---: | --- | --- | ---: | ---: | --- |"])
    for item,c in zip(a["positions"],p["cases"],strict=True):
        rows.append(f"| {c['openingSeed']} | {c['side']} | {item['moveNumber']} | {c['native']} | {c['expert']} | {item['originalPoints']:g} | {item['changedPoints']:g} | {', '.join(item['allTransitions'])} |")
    rows.extend(["",f"[Preregistered protocol](../benchmarks/plans/{source.name}.json) · [Terminal results](../results/{source.name}/result.json) · [Independent replay audit](../results/{review.name})",""])
    return "\n".join(rows)


if __name__=="__main__":
    source,review,output=map(Path,sys.argv[1:])
    document=render(source,review)
    if output.exists():assert output.read_text()==document
    else:
        with output.open("x") as f:f.write(document)
