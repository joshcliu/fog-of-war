"""Test genuinely time-limited group ordering, then play any qualifying challengers."""
import gzip
import json
import os
from pathlib import Path
import queue
import subprocess
import sys
import tempfile
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from statistics import mean
from unittest.mock import patch
import chess
import build as builder
import study as base
from build import ROOT, HERE, BASE, MODES, engine, field
from benchmarks.v7_parent_priority.study import wire

def header():
    src=(HERE/'group.hpp').read_text()
    return src[:src.index('inline Result preview(')]+(HERE/'stream.inc').read_text()

def build(out,weights):
    with tempfile.TemporaryDirectory(dir=out) as td:
        d=Path(td);(d/'group.hpp').write_text(header());(d/'overlap.inc').write_bytes((HERE/'overlap.inc').read_bytes())
        with patch.object(builder,'HERE',d):return builder.build(out,weights)

def replays(p,out,lanes):
    prior=ROOT/p['previousStudy']
    weights=(prior/'model.hpp').read_text()
    (out/'model.hpp').write_text(weights);engine.save(out/'model.json',field.read(prior/'model.json'))
    old=(ROOT/'benchmarks/v7_parent_priority/probe.cpp').read_text().split('int main(int argc,char**argv) {')[0]
    probe=(HERE/'probe.cpp').read_text()
    probe=builder.replace(probe,'for(size_t i=0;i<order.size();++i){','''std::string fullFen;std::getline(std::cin>>std::ws,fullFen);
    auto real=from_fen(fullFen);Evidence oracle(truth.c_str(),us);
    if(real.pieces!=oracle.pieces||real.colors!=oracle.colors||real.turn!=us)return 6;
    const auto realEdges=replies(real,us);
    for(size_t i=0;i<order.size();++i){''')
    probe=builder.replace(probe,'std::cout<<order[i]', '''WitnessSet predicted;U fingerprint=37;
        for(const auto& b:r.boards){
            fingerprint=fingerprint*1099511628211ULL^Hash{}(b);
            auto edges=replies(b,us);predicted.insert(edges.begin(),edges.end());
        }
        size_t tp=0;for(const auto& edge:predicted)tp+=realEdges.count(edge);
        std::cout<<fingerprint<<' '<<realEdges.size()<<' '<<tp<<' '<<(predicted.size()-tp)<<' '<<order[i]''')
    driver=out/'stream-probe.cpp';binary=out/'stream-probe'
    driver.write_text('#include "'+str(BASE/'sources/belief.cpp')+'"\n'+old+'\n'+header()+'\n'+weights+'\n'+(HERE/'witness.inc').read_text()+'\n'+probe)
    subprocess.run(['c++','-O3','-std=c++17','-Werror=return-type',driver,'-o',binary],check=True)
    available=queue.Queue()
    for l in lanes[:16]:available.put(l[0])
    def one(item):
        i,c=item;cpu=available.get()
        try:
            dest=out/'diagnostic'/str(i);dest.mkdir(parents=True)
            replay=ROOT/c['folder']/'replay.json.gz'
            with gzip.open(replay,'rt') as stream:g=json.load(stream)
            ply=2*(c['turn']-1)+int(c['side']=='black')
            board=field.ref.FowBoard()
            for fr in g['frames'][1:ply+1]:board.push(chess.Move.from_uci(fr['move']))
            text=wire(c,False)+board.fen(en_passant='fen',promoted=True)+'\n'
            proc=subprocess.run(['taskset','-c',str(cpu),'prlimit','--as=6442450944','--',binary,'test',c['side'],str(c['seed']),str(p['probeSeed']+i)],input=text,text=True,capture_output=True,timeout=600)
            (dest/'output.txt').write_text(proc.stdout);(dest/'stderr.txt').write_text(proc.stderr)
            if proc.returncode:raise RuntimeError(str(c['folder'])+' '+proc.stderr[-800:])
            keys=('fingerprint','trueEdges','correct','false','mode','surveyed','expanded','groups','boards','seconds','first','placement','threat','nextAlive','nextPlacement','nextThreat')
            arms={}
            for line in proc.stdout.splitlines():
                r={k:float(v) if k in ('seconds','first') else int(v) for k,v in zip(keys,line.split(),strict=True)}
                arms[MODES[r['mode']]]=r
            assert set(arms)==set(MODES)
            engine.save(dest/'audit.json',dict(case=c,arms=arms))
            return arms
        finally:available.put(cpu)
    with ThreadPoolExecutor(max_workers=available.qsize()) as threads:tt=list(threads.map(one,enumerate(p['diagnostic'])))
    metrics={};eligible=[]
    for mode in MODES:
        arm=[t[mode] for t in tt];u=[t['uniform'] for t in tt]
        def util(r):return (r['correct']-.1*r['false'])/max(1,r['trueEdges'])
        gains=[util(r)-util(v) for r,v in zip(arm,u)]
        # Scores are paired by distinct opening family; false threat witnesses cost one tenth.
        vals={k:sum(r[k] for r in arm) for k in ('trueEdges','correct','false','threat','nextAlive','nextThreat','nextPlacement')}
        vals.update(different=sum(r['fingerprint']!=v['fingerprint'] for r,v in zip(arm,u)),ready=sum(r['boards']>=32 for r in arm),
                 utilityGain=mean(gains),paired95=base.interval(gains,p['bootstrapSeed']),
                 medianParents=base.median(r['expanded'] for r in arm),
                 p95Seconds=sorted(r['seconds'] for r in arm)[int(.95*(len(arm)-1))])
        metrics[mode]=vals
        if mode!='uniform' and (vals['different']>=8 and vals['ready']>=12 and vals['utilityGain']>0 and
                vals['correct']>=sum(v['correct'] for v in u) and vals['p95Seconds']<=.030
                and all(vals[k]>=sum(v[k] for v in u)-1 for k in ('threat','nextAlive','nextThreat'))):
            eligible.append(mode)
    if eligible:eligible=['uniform',*eligible]
    engine.save(out/'diagnostic.json',dict(cases=len(tt),metrics=metrics,eligible=eligible,model=engine.digest(out/'model.hpp')))
    return weights,eligible

if __name__=='__main__':
    path=Path(sys.argv[1]).resolve();p=field.read(path)
    if len(sys.argv)==2:
        with field.bank.compute_slot(p['id']),patch.object(base,'replays',replays),patch.object(base,'build',build),patch.object(base,'__file__',__file__):
            base.run(p,path)
    elif sys.argv[2]=='--lane':
        with patch.object(field.prior.isolated_bank_study,'ObservedStops',field.prior.PatientStops):
            field.prior.isolated_bank_study.lane_contract(Path(sys.argv[3]))
    else:base.play(p,Path(sys.argv[2]))
