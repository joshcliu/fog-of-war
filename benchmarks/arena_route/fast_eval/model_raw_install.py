"""Worker fast93: the opponent's move model in the tree reads the engine's values, not the learned ones.

  python model_raw_install.py WORKER_DIR [--check]

Applied after fogvalue_install.py (fast92). The move model (FOW_MODEL_MIX, fast62/63) adds engine terms whose weights
and thresholds (0.3 and 0.03) were fitted on tanh(cp/600). With FOW_FOG_VALUE on, fast92 writes the learned value into
the children before the model reads them: about half as large early and larger late, so the modelled opponent would be
too random early and too sure late. Here each child also keeps the engine's value, and the model reads that. With
FOW_FOG_VALUE=0 or FOW_MODEL_MIX=0 the worker plays exactly as fast92.

--check only reports whether every edit applies.
"""
import sys
from pathlib import Path

SEARCH = [
    ('    int arrived=-1;                // square the move into this node landed on\n',
     '    int arrived=-1;                // square the move into this node landed on\n'
     '    float engine=0.f;              // fast93: the engine\'s value of this leaf before the learned form (our side\'s view)\n', 1),
    ('                if(fog_blend>0.){leaf=fog_value(', '                if(fog_blend>0.){children[i]->engine=float(leaf);leaf=fog_value(', 1),
    ('                if(fog_blend>0.){worth=fog_value(', '                if(fog_blend>0.){children[i]->engine=float(worth);worth=fog_value(', 1),
    ('            v[i]=float(-node->children[i]->value);                                     // the mover is the opponent\n',
     '            const auto& child=*node->children[i];                                      // the mover is the opponent\n'
     '            v[i]=float(-(fog_blend>0.&&!child.terminal?double(child.engine):child.value));   // fast93: the engine\'s value\n', 1),
]


def main():
    native = Path(sys.argv[1]) / 'native'
    text = (native / 'search.hpp').read_text()
    bad = 0
    for old, new, count in SEARCH:
        if text.count(old) != count:
            bad += 1
            print(f'search.hpp: {text.count(old)} matches (wanted {count}) for {old[:80]!r}')
        text = text.replace(old, new)
    if bad:
        sys.exit(f'{bad} edits do not apply; nothing written')
    if '--check' in sys.argv:
        print('all edits apply')
        return
    (native / 'search.hpp').write_text(text)
    print('fast93 edits written')


if __name__ == '__main__':
    main()
