"""Build three clocks on exactly the same frozen sighting and preparation engine."""
import json
from pathlib import Path
import shutil
import subprocess
from zipfile import ZipFile
from benchmarks.v8_sighting_preparation import package

HERE = Path(__file__).resolve().parent
POLICIES = ('current', 'next', 'adaptive')


def replace(text, old, new):
    if text.count(old) != 1:
        raise ValueError('Unexpected frozen source: ' + old[:80])
    return text.replace(old, new)


def native(out):
    src = out/'sources'
    shutil.copytree(package.BUILD/'sources', src)
    shutil.copy2(HERE/'allocation.hpp', src/'allocation.hpp')
    header = src/'search.hpp'
    code = replace(header.read_text(), '#include "client.hpp"', '#include "allocation.hpp"\n#include "client.hpp"')
    anchor = '        double loop_end='
    code = replace(code, anchor, '''        const char* budgetPolicy=std::getenv("FOGITOS_V8_ALLOCATION");
        fogitos_timing::Allocation allocation;
        size_t matchedPrepared=0, priorPrepared=prepaid.size();
        if(budgetPolicy && mode=="prepare" && eligible) {
            // Only live roots consistent with this player's new private observation count.
            std::set<const Node*> currentNodes;
            for(const auto& root:roots)
                if(root.node->histories[me]==history)currentNodes.insert(root.node.get());
            for(const auto& weak:prepaid)
                if(auto node=weak.lock())matchedPrepared+=currentNodes.count(node.get());
            const double slack=hard_deadline-now()-(1.1*seconds+.4+.4);
            allocation=fogitos_timing::allocate(budgetPolicy,true,spare_bank,slack,matchedPrepared,priorPrepared);
            seconds+=allocation.current/1.1; // The solver sets aside a further 10% for settling.
        }
''' + anchor)
    code = replace(code, 'std::min(begin+.4,hard_deadline-.20)',
                   'std::min(begin+.4+allocation.next,hard_deadline-.20)')
    anchor = '            m.text("nightMode",mode);'
    code = replace(code,anchor,'''            if(budgetPolicy){
                m.text("budgetPolicy",budgetPolicy);
                m.set("extraCurrentSeconds",allocation.current);
                m.set("extraNextSeconds",allocation.next);
                m.set("priorPrepared",priorPrepared);
                m.set("matchedPrepared",matchedPrepared);
            }
'''+anchor)
    header.write_text(code)
    subprocess.run(['c++','-std=c++17','-O2','-I',src,HERE/'contract.cpp','-o',out/'contract'],check=True)
    subprocess.run([out/'contract'],check=True)
    subprocess.run(['c++','-std=c++17','-O3','-pthread',src/'brain.cpp','-o',out/'brain'],check=True)
    return src


def archive(parent, target, policy, src, brain):
    if policy not in POLICIES or brain.read_bytes()[:4] != b'\x7fELF':
        raise ValueError('A Linux qualification build and a registered policy are required')
    with ZipFile(parent) as original, ZipFile(target,'x') as output:
        checks={}
        def write(info,data):
            output.writestr(info,data)
            checks[info.filename]=package.sha(data)
        for info in original.infolist():
            name=info.filename
            if name=='SHA256SUMS':
                continue
            data=original.read(name)
            if name=='bin/brain':
                data=brain.read_bytes()
            elif name=='native/search.hpp':
                data=(src/'search.hpp').read_bytes()
            elif name=='launch.py':
                data=replace(data.decode(),'        FOGITOS_NIGHT="prepare",',
                    f'        FOGITOS_NIGHT="prepare",\n        FOGITOS_V8_ALLOCATION="{policy}",').replace(
                    'checkpoint="v8-sighting-preparation-rc1"', f'checkpoint="v8-timing-{policy}"').encode()
            elif name=='candidate.json':
                data=(json.dumps(dict(name=target.name, parent=package.sha(parent.read_bytes()),
                    brain=package.sha(brain.read_bytes()),flags=dict(package.FLAGS, FOGITOS_V8_ALLOCATION=policy)),sort_keys=True)+'\n').encode()
            elif name=='README.md':
                data=(data.decode().replace('Fogitos v8 Sighting and Preparation RC1','Fogitos v8 Timing '+policy)+
                      f'\nThis frozen research build also applies the {policy} clock rule to at most one additional second per turn.\n').encode()
            write(info,data)
        import copy
        info=copy.copy(original.getinfo('native/search.hpp'))
        info.filename='native/allocation.hpp'
        write(info,(src/'allocation.hpp').read_bytes())
        manifest=''.join(f'{h}  {n}\n' for n,h in sorted(checks.items()))
        output.writestr(original.getinfo('SHA256SUMS'),manifest.encode())
    with ZipFile(target) as archive:
        assert archive.testzip() is None and target.stat().st_size<=128*1024**2
    return package.sha(target.read_bytes())
