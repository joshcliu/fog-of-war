"""Keep the two seats of a seed and exact eight-ply opening lines together."""
from collections import Counter,defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import sys
import tarfile


def inventory(source, amended=False):
    parents={}
    def root(x):
        parents.setdefault(x,x)
        while x!=parents[x]:
            parents[x]=parents[parents[x]]
            x=parents[x]
        return x
    cases={}; train_families=set()
    with tarfile.open(source) as archive:
        for m in archive:
            if not m.name.endswith('.json.gz'):continue
            cohort,stem=Path(m.name).parts
            arm,pair,color=stem.split('.')[0].split('-')
            game=json.loads(gzip.decompress(archive.extractfile(m).read()))
            moves=' '.join(f['move'] for f in game['frames'][1:9])
            family=hashlib.sha256(moves.encode()).hexdigest()
            if not cohort.startswith('v11rc7-'):
                members={root(('opening',family)),root(('pair',cohort,pair))}
                first=min(members)
                for key in members:parents[key]=first
            cases[m.name]=(cohort,family)
    groups=defaultdict(list)
    for key,(cohort,opening) in cases.items():
        if not cohort.startswith('v11rc7-'):
            groups[root(('opening',opening))].append(key)
    splits={}
    for names in groups.values():
        bucket=int(min(cases[n][1] for n in names),16)%10
        part='unused' if bucket<3 else 'validation' if bucket==3 else 'train'
        for n in names:
            splits[n]=part
            if part=='train':train_families.add(cases[n][1])
    if amended:
        pairs=defaultdict(list)
        for n,(cohort,opening) in cases.items():
            if not cohort.startswith('v11rc7-'):
                pair=Path(n).name.split('-')[1]
                pairs[cohort,pair].append(n)
        splits={};train_families=set()
        for names in pairs.values():
            buckets={'validation' if int(cases[n][1],16)%10<4 else 'train' for n in names}
            group=buckets.pop() if len(names)==2 and len(buckets)==1 else 'unused'
            for n in names:
                splits[n]=group
                if group=='train':train_families.add(cases[n][1])
    for n,(cohort,opening) in cases.items():
        if n not in splits: splits[n]='test-seen-opening' if opening in train_families else 'test-novel-opening'
    return splits,dict(games=dict(Counter(splits.values())),components=len(groups),
                       largest=max(map(len,groups.values())),trainingOpenings=len(train_families),
                       sourceSha256=hashlib.sha256(Path(source).read_bytes()).hexdigest())


if __name__=='__main__':
    _, report=inventory(sys.argv[1], '--amended' in sys.argv)
    print(json.dumps(report,indent=2))
