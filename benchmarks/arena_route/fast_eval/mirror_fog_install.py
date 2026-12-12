"""Worker fast94: mirror boards are valued the way the tree's own leaves are.

  python mirror_fog_install.py WORKER_DIR [--check]

Applied after model_raw_install.py (fast93). With FOW_MIRROR the opponent's regrets at a node weigh its replies' values
on boards it cannot tell from the real one (fast82). Those values were the engine's, while with FOW_FOG_VALUE the real
board's are the learned ones (about half as large early), so a mirror would have counted about twice its share. Here a
mirror's replies go through the same learned form, and a reply that ends the game has its exact value. With FOW_MIRROR
unset the worker plays exactly as fast93.

--check only reports whether every edit applies.
"""
import sys
from pathlib import Path

SEARCH = [
    ('                for(size_t i=0;i<values.size();i++)row[i]=float(values[i]*(me?1:-1));\n',
     '                for(size_t i=0;i<values.size();i++){\n'
     '                    const auto end=terminal(boards[i]);double worth=(end?*end:double(values[i]))*(me?1:-1);   // fast94\n'
     '                    if(!end&&fog_blend>0.)worth=fog_value(boards[i],me,worth,fog_blend,fog_form,slip_on&&leaf_silent>0.);\n'
     '                    row[i]=float(worth);\n'
     '                }\n', 1),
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
    print('fast94 edits written')


if __name__ == '__main__':
    main()
