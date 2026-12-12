"""Descriptive readback of stock-vs-arm choices and costs after the sealed decision."""
from collections import Counter
import json
import statistics

from comparison import ARMS
from grade import points


def summarize(build):
    choices=Counter()
    per_color={}
    departures=[]
    ended=Counter()
    bounds={a:[] for a in ARMS}
    for d in sorted(build.glob("origin-*")):
        result=json.loads((d/"result.json").read_text())
        color=result["color"]
        bycolor=per_color.setdefault(color, Counter())
        if not result["disagreement"]:
            ended[points(color,result["terminal"][0])]+=1
        for file in sorted(d.glob("decision-*.json")):
            work=json.loads(file.read_text())
            if work["incomplete"]:
                continue
            a,b=(work["answers"][arm] for arm in ARMS)
            stock=a["proposal"]["moveA"]
            if a["move"]==stock and b["move"]==stock:
                category="bothStock"
            elif a["move"]==stock:
                category="pairedOnly"
            elif b["move"]==stock:
                category="independentOnly"
            elif a["move"]==b["move"]:
                category="bothSameNewMove"
            else:
                category="bothDifferentNewMoves"
            choices[category]+=1
            bycolor[category]+=1
            if category!="bothStock":
                departures.append(dict(origin=d.name,turn=int(file.stem.split("-")[1]),category=category,
                    stock=stock,paired=b["move"],independent=a["move"],reply=a["proposal"]["reply"]))
            for arm in ARMS:
                native=work["answers"][arm]
                bounds[arm].append((native["nodesAfter"]-native["nodesBefore"],
                    native["evaluatorCallsAfter"]-native["evaluatorCallsBefore"],native["workMicros"],
                    int(round(1e6*work["workSeconds"][arm]))))
    return dict(choices=dict(choices),byColor={k:dict(v) for k,v in per_color.items()},
        completeOrdinaryStockPaths={str(k):v for k,v in sorted(ended.items())},departures=departures,
        medianWork={arm:dict(zip(("addedTreeNodes","evaluatorQueries","nativeMicroseconds","chargedBeforeMatchingMicroseconds"),
                                 [statistics.median(v) for v in zip(*rows)])) for arm,rows in bounds.items()})
