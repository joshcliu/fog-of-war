"""Explain the first Black reply on sealed pairs, conditioning on the two private signals."""
from collections import Counter
import json
from pathlib import Path
import sys


def summarize(directory):
    panel={b["id"]:b for b in json.loads((directory/"panel.json").read_text())}
    ledger=[json.loads(line) for line in (directory/"closed.jsonl").read_text().splitlines()]
    results={}
    for label,ids in {
        "identicalBlackViews":[b for b in panel if panel[b]["identicalBlackView"]],
        "differentBlackViews":[b for b in panel if not panel[b]["identicalBlackView"]],
        "RC18ForecastsImmediateWhiteWin":[b for b in panel if panel[b]["modelPredictsImmediateWin"]],
        "all":list(panel)}.items():
        counts=Counter(); pair_counts=Counter()
        for row in ledger:
            if row["id"] not in ids:continue
            rd,rg=(row["arms"][a] for a in ("rd8","rg1"))
            counts["pairs"]+=1
            first=(rd["blackReply"],rg["blackReply"])
            same=all(u is not None for u in first) and first[0]==first[1]
            counts["bothHadBlackReply"]+=int(all(u is not None for u in first))
            counts["sameBlackMove"]+=int(same)
            if same:
                # The actual Black action agrees. The different White move changes its tactical effect.
                flags=(rd["blackLeavesKingCapturable"],rg["blackLeavesKingCapturable"])
                counts["sameMoveWhiteImmediateBoth" if all(flags) else "sameMoveWhiteImmediateRd8Only" if flags[0] else
                       "sameMoveWhiteImmediateRg1Only" if flags[1] else "sameMoveWhiteImmediateNeither"]+=1
            counts["actualRd8BlackReplyOutsidePredictedSupport"]+=int(
                first[0] is not None and first[0] not in panel[row["id"]]["policyReplies"])
            pair_counts[rd["ending"]["result"]+" / "+rg["ending"]["result"]]+=1
        results[label]=dict(counts=counts,pairedWdl=dict(pair_counts))
    return results


if __name__=="__main__":
    print(json.dumps(summarize(Path(sys.argv[1])),indent=2))
