"""Apply the optional exact lookup to a private copy of the frozen RC13 source."""
import hashlib
from pathlib import Path
import shutil


def install(native):
    source = native / 'belief.cpp'
    if source.is_symlink() or source.stat().st_nlink != 1:
        raise ValueError('Expected an independent source copy')
    data = source.read_bytes()
    if hashlib.sha256(data).hexdigest() != 'c2058c638c1efaf77da70110ffde928d7cce682ba8312fd0f195d11692c544a3':
        raise ValueError('Unexpected RC13 belief source')
    text = data.decode()
    signature = 'U slides(int square,U occupied,bool diagonal,bool straight) {'
    marker = 'bool attacked(const State& s,int square,bool side) {'
    if text.count(signature) != 1 or text.count(marker) != 1:
        raise ValueError('Unexpected lookup integration point')
    text = text.replace(signature, signature.replace('U slides(', 'inline U walking_slides('))
    wrapper = '''#ifdef FOW_RC13_LOOKUP_RAYS
#include "lookup.hpp"
#endif
inline U slides(int square,U occupied,bool diagonal,bool straight) {
#ifdef FOW_RC13_LOOKUP_RAYS
    return ray_lookup::slides(square,occupied,diagonal,straight);
#else
    return walking_slides(square,occupied,diagonal,straight);
#endif
}
'''
    shutil.copyfile(Path(__file__).with_name('lookup.hpp'), native / 'lookup.hpp')
    source.write_text(text.replace(marker, wrapper + marker))
