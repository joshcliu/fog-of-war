"""Carry private-history probabilities into the shortlist, hidden replies and shared follow-ups."""
from copy import copy
from ctypes import POINTER,c_double
from pathlib import Path
from types import SimpleNamespace
import subprocess

from benchmarks.conditional_king.policy import FEATURES
from benchmarks.king_posterior.runtime import Instrument
from benchmarks.opponent_slip.native import replace
from benchmarks.private_danger.histogram import king_square
from benchmarks.strategic_options.policy import Options
from benchmarks.strategic_options.survey import HERE,model_paths
from benchmarks.submission_composition.study import ROOT,read

MODEL=ROOT/'results/sketch5-conditional-king-2026-11-17-v1/model.json'
RATES=ROOT/'results/private-enemy-king-filter-v1/model.json'


def compile_model(out,after_reply):
    original=(HERE/'options.cpp').read_text()
    leaf=HERE/('reply_material.hpp' if after_reply else 'fast_leaf.hpp')
    start=original.index('double leaf('); end=original.index('struct Group {',start)
    common=original[:start]+leaf.read_text()+'\n'+original[end:]
    profile=common[common.index('extern "C" int options_profile'):common.index('extern "C" int options_known')]
    profile=replace(profile,'int options_profile','int weighted_profile')
    profile=replace(profile,'int options_evaluate','int weighted_evaluate')
    profile=replace(profile,'int* survivors) {','int* survivors, const double* weights) {')
    profile=replace(profile,'double* stats) {','double* stats, const double* weights) {')
    profile=replace(profile,'*survivors=0;','*survivors=0; double total_weight=0.;')
    profile=replace(profile,'++*survivors;', '++*survivors; double w=weights[i]; total_weight+=w;')
    for a,b in [('v[0]+=1.','v[0]+=w'),('v[1]+=!survived(after,after.turn)','v[1]+=w*(!survived(after,after.turn))'),
                ('v[2]+=double(danger)','v[2]+=w*danger'),('features[k]/=*survivors','features[k]/=total_weight')]:
        profile=replace(profile,a,b)
    profile=replace(profile,'int live=0,edges=0;', 'int live=0,edges=0; double total_weight=0.;')
    profile=replace(profile,'++live;', '++live; const double w=weights[i]; total_weight+=w;')
    for a,b in [('total-=1.;terminal+=1.','total-=w;terminal+=w'),('total+=1.;terminal+=1.','total+=w;terminal+=w'),
                ('if(after.halfmove>=100){terminal+=1.','if(after.halfmove>=100){terminal+=w;'),
                ('if(r.mass<=0.)continue;','const double mass=w*r.mass; if(mass<=0.)continue;')]:
        profile=replace(profile,a,b)
    left,mark,right=profile.partition('++edges;')
    assert mark
    right=right.replace('r.mass','mass')
    profile=left+mark+right
    for a,b in [('g.mass/live','g.mass/total_weight'),('mass/live-1.','mass/total_weight-1.'),
                ('total/live;stats[1]=terminal/live','total/total_weight;stats[1]=terminal/total_weight')]:
        profile=replace(profile,a,b)
    path=out/('after' if after_reply else 'before')
    source=path.with_suffix('.cpp');source.write_text(common+profile)
    lib=path.with_suffix('.so')
    subprocess.run(['c++','-O3','-std=c++17','-shared','-fPIC','-I',HERE,source,'-o',lib],check=True)
    return lib


def weighted_solver(engine,weights):
    assert all(w>0 for w in weights)
    array=(c_double*len(weights))(*weights)
    lib=engine.lib
    for original,extra in [(lib.options_profile,lib.weighted_profile),(lib.options_evaluate,lib.weighted_evaluate)]:
        extra.argtypes=[*original.argtypes,POINTER(c_double)]
    def profile(*args):
        assert args[1]==len(array)
        return lib.weighted_profile(*args,array)
    def evaluate(*args):
        assert args[1]==len(array)
        return lib.weighted_evaluate(*args,array)
    result=copy(engine)
    result.lib=SimpleNamespace(options_profile=profile,options_evaluate=evaluate)
    return result


def tracker(white):
    model=read(MODEL)
    assert tuple(model['features'])==FEATURES
    return Instrument(white,model,read(RATES)['rates'])


def root_weights(instrument,fens):
    # Only the opposing king's square is relevant. Keep every board, including
    # multiple boards with the same square, in its original order.
    from collections import Counter
    from benchmarks.conditional_king.policy import predict
    sym='k' if instrument.white else 'K'
    if instrument.exhausted or sym in instrument.reader.seen.view:return [1.]*len(fens)
    squares=[king_square(f,sym) for f in fens];counts=Counter(squares)
    if len(counts)<=1:return [1.]*len(fens)
    row=instrument.reader.features(counts)
    probs=dict(zip(row['squares'],predict(row,instrument.model),strict=True))
    return [float(probs[s])*len(fens)/counts[s] for s in squares]
