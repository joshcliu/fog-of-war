"""Read one previously completed material proposal and its current risk evidence."""
def alternative(row):
    if not (row.get("anytimeSearch") or {}).get("usedCheckedCheckpoint") or not row.get("guardIncomplete"):
        return None
    guards = row["guards"]
    completed = [g for g in guards if g["completed"]]
    if not completed:
        return None
    last = completed[-1]
    if last["name"] != "_commit_material_check" or last["input"] == last["output"] or last["output"] == row["move"]:
        return None
    index = guards.index(last)
    if not any(not g["completed"] for g in guards[index+1:]):
        return None
    original, new = row["move"], last["output"]
    check = row.get("kingGuard") or {}
    counts = check.get("counts") or {}
    values = check.get("values") or {}
    size = check.get("worlds") or 0
    supported = bool(check.get("completed") and size and
                     check.get("endpoint") == row["endpoint"] and check.get("digest") == row["digest"] and
                     all(a in counts and counts[a][0] == size and a in values for a in (original,new)))
    switch = bool(supported and counts[new][1] < counts[original][1] and values[new] >= values[original] - .2)
    return dict(actions=[original, new], switch=switch, fullSupport=supported, boards=size,
                exposure=[counts.get(m) for m in (original, new)], values=[values.get(m) for m in (original, new)])
