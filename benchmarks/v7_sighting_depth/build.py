"""Retain each child’s original evaluation separately from its mutable search value."""
from pathlib import Path
import shutil
import subprocess

from benchmarks.v7_sighting_games.build import ROOT, digest, once

HERE = Path(__file__).resolve().parent
PARENT = ROOT / 'results/sketch5-v7-reveal-and-sighting-300-2026-11-24-v1'
FLAG = 'FOGITOS_SIGHTING_MATCHED_DEPTH'


def build(plan, out):
    src = out / 'sources'
    shutil.copytree(PARENT / 'sources', src)
    header = src / 'search.hpp'
    body = once(header.read_text(), 'double value=0.;\n    bool terminal',
                'double value=0.;\n    double initialValue=0.;\n    bool terminal')
    anchor = 'children[i]->value=values[i]*(me?1:-1);'
    body = once(body, anchor, anchor + '''
            // Snapshot both terminal and evaluated children before publishing them to any worker.
            for (auto& child : children) child->initialValue = child->value;''')
    body = once(body, '    struct SightingWork {', '''
    const bool matchedDepth = std::getenv("FOGITOS_SIGHTING_MATCHED_DEPTH") != nullptr;
    const bool auditDepth = std::getenv("FOGITOS_SIGHTING_DEPTH_AUDIT") != nullptr;
    struct SightingWork {
        int valuesRead=0, changedValues=0, changedAdvice=0, changedScore=0;''')
    body = once(body, '        std::vector<SightingRow> rows;', '''
        std::vector<SightingRow> rows, shadowRows;''')
    body = once(body, '                for(size_t b=0;b<node->children.size();++b){',
                '                Vec previousValues;\n                for(size_t b=0;b<node->children.size();++b){')
    body = once(body, '''                    // Node value is the native first evaluation, in our perspective.
                    r.replyValues.push_back((1.-node->children[b]->value)*.5);''', '''
                    const auto& child = node->children[b];
                    const double value = matchedDepth ? child->initialValue : child->value;
                    r.replyValues.push_back((1. - value) * .5);
                    if (matchedDepth) {
                        ++work.valuesRead;
                        work.changedValues += child->initialValue != child->value;
                        if (auditDepth) previousValues.push_back((1. - child->value) * .5);
                    }''')
    body = once(body, '                rows.push_back(std::move(r));', '''
                if (matchedDepth && auditDepth) {
                    shadowRows.push_back({a, prefix, r.menu, r.view, r.mass, std::move(previousValues)});
                }
                rows.push_back(std::move(r));''')
    body = once(body, '        if(std::abs(work.difference)<1e-7', '''
        if (matchedDepth && auditDepth) {
            const auto oldAdvice = price_sightings(shadowRows);
            double oldDifference = 0.;
            for (size_t i=0; i<rows.size(); ++i) {
                const auto candidate = rows[i].candidate;
                const double sign = candidate == 0 ? 1. : -1.;
                oldDifference += sign * rows[i].mass * oldAdvice[i].delta / prior[candidate];
                work.changedAdvice += oldAdvice[i].after != advice[i].after ||
                                      oldAdvice[i].before != advice[i].before;
            }
            work.changedScore = std::abs(oldDifference - work.difference) > 1e-7;
        }
        if(std::abs(work.difference)<1e-7''')
    body = once(body, '            m.set("sightCalls",sight.calls);', '''
            if (matchedDepth) {
                m.set("sightValuesRead",sight.valuesRead); m.set("sightValuesChanged",sight.changedValues);
                if (auditDepth) {
                    m.set("sightAdviceChanged",sight.changedAdvice); m.set("sightScoreChanged",sight.changedScore);
                }
            }
            m.set("sightCalls",sight.calls);''')
    header.write_text(body)
    subprocess.run(['c++','-std=c++17','-O3','-pthread',src/'brain.cpp','-o',out/'brain'],check=True)
    contract = ROOT/'benchmarks/v7_sighting_games/contract.cpp'
    subprocess.run(['c++','-std=c++17','-O2','-pthread','-I',src,contract,'-o',out/'contract'],check=True)
    return dict(brain=digest(out/'brain'),search=digest(header),parent=digest(PARENT/'brain'),
                contract=subprocess.check_output([out/'contract'],text=True).strip())
