"""Select openings prospectively from completed terminal returns on balanced seed panels."""
from collections import Counter

COLORS=("white","black")

def rank(rows):
    cells={}
    for row in rows:
        cells.setdefault(row["arm"],[]).append(row)
    assert len({tuple(sorted(r["seed"] for r in group)) for group in cells.values()})==1
    def order(arm):
        group=sorted(cells[arm],key=lambda r:r["seed"])
        # Prefer agreement between the odd and even training streams at equal scores.
        halves=[sum(r["points"] for r in group[i::2]) for i in (0,1)]
        return (-sum(halves),-min(halves),arm)
    return sorted(cells,key=order),cells

def after_first(rows):
    result={}
    for color in COLORS:
        order,cells=rank([r for r in rows if r["color"]==color and r["arm"]!="native"])
        winner=order[0]
        keys=Counter(r["turnTwo"]["bookKey"] for r in cells[winner] if r["turnTwo"])
        key=min(keys,key=lambda k:(-keys[k],k)) if keys else None
        first=dict(first=winner)
        policies={"first-only":first}
        if key and keys[key]>=4:
            menus={tuple(r["turnTwo"]["bookLegal"]) for r in cells[winner] if r["turnTwo"] and r["turnTwo"]["bookKey"]==key}
            if len(menus)!=1:raise RuntimeError("same private history has different legal menus")
            for action in menus.pop():
                policies["second-"+action]=dict(**first,key=key,second=action)
        result[color]=dict(policies, native={})
    return result

def shortlist(rows,policies):
    selected={}
    for color in COLORS:
        side=[r for r in rows if r["color"]==color]
        eligible=[r for r in side if r["arm"].startswith("second-")]
        chosen=rank(eligible)[0][:2] if eligible else []
        selected[color]={k:policies[color][k] for k in ("native","first-only",*chosen)}
    return selected

def freeze(rows,policies):
    book={}
    for color in COLORS:
        order,cells=rank([r for r in rows if r["color"]==color])
        control=sum(r["points"] for r in cells["native"])
        best=next(a for a in order if a!="native")
        points=sum(r["points"] for r in cells[best])
        key=best if points>=10 and points>=control+2 and all(not r["failedSide"] for r in cells[best]) else "native"
        book[color]=dict(selected=key,policy=policies[color][key],points=points,control=control)
    return book
