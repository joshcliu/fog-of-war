"""Allocate disjoint NUMA-local lanes using measured available CPU time.

No host-load admission threshold and no changes to other users' processes.
A short measurement chooses placement once; it does not prove arena equivalence.
"""
import os
from pathlib import Path
import time


def choose(topology,idle,count):
    seen=set();nodes={}
    for cpu,entry in topology.items():
        siblings=tuple(sorted(entry['siblings']))
        assert len(siblings)==2 and int(cpu) in siblings
        if siblings in seen:continue
        seen.add(siblings)
        score=sum(idle[c] for c in siblings)/2
        nodes.setdefault(entry['node'],[]).append((score,siblings))
    candidates=[]
    for node,cores in sorted(nodes.items()):
        cores.sort(key=lambda item:(-item[0],item[1]))
        for i in range(0,len(cores)-1,2):
            (s0,c0),(s1,c1)=cores[i:i+2]
            candidates.append(dict(cpus=list(c0+c1),node=node,idle=(s0+s1)/2))
    candidates.sort(key=lambda x:(-x['idle'],x['cpus']))
    selected=candidates[:count]
    assert len(selected)==count and len({c for l in selected for c in l['cpus']})==4*count
    return selected


def contracts():
    topology={str(c):dict(siblings=[c%4,c%4+4],node='n') for c in range(8)}
    idle={c:(.9 if c%4 in (2,3) else .01) for c in range(8)}
    lanes=choose(topology,idle,2)
    assert lanes[0]['cpus']==[2,6,3,7] and lanes[1]['cpus']==[0,4,1,5]
    return dict(passed=True,disjointPhysicalCores=True,availableCoresFirst=True)


def hardware(resource,count):
    from benchmarks.misty_issue_combination.parallel_remainder import hardware as inventory
    result=inventory(resource,count)
    cpus={int(c) for c in result['topology']}
    def counters():
        rows={}
        for line in Path('/proc/stat').read_text().splitlines():
            fields=line.split()
            if fields and fields[0][3:].isdigit() and fields[0].startswith('cpu'):
                cpu=int(fields[0][3:]);values=list(map(int,fields[1:9]))
                if cpu in cpus:rows[cpu]=(sum(values),values[3])
        assert set(rows)==cpus
        return rows
    before=counters();started=time.monotonic();time.sleep(resource['placementSampleSeconds']);after=counters()
    idle={}
    for c in cpus:
        total=after[c][0]-before[c][0];available=after[c][1]-before[c][1]
        assert total>0 and 0<=available<=total
        idle[c]=available/total
    selected=choose(result['topology'],idle,len(result['lanes']))
    result['placementSample']=dict(seconds=time.monotonic()-started,before=before,after=after,idleByCpu=idle,selected=selected)
    result['originalSequentialLanes']=result['lanes']
    result['lanes']=[x['cpus'] for x in selected]
    result['placementOnlyNoAdmissionThreshold']=True
    result['loadAverage']=os.getloadavg()
    return result
