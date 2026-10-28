"""Separate repair-only snapshot; preserve the failed longer-retry study."""
from pathlib import Path
import shutil

from reliability_fixes import build as original
from run_clock_smoke import replace_once


def build(output, slot_fd):
    support = output / 'repair-support'
    support.mkdir(exist_ok=False)
    for path in original.SUPPORT.iterdir():
        if path.suffix in ('.hpp', '.cpp'):
            shutil.copy2(path, support / path.name)
    header = support / 'belief_updates.hpp'
    header.write_text(replace_once(header.read_text(),
        'belief_retry_budget(true,hard_end-now(),turn_left)',
        'belief_retry_budget(false,hard_end-now(),turn_left)'))
    test = support / 'belief_tests.cpp'
    text = replace_once(test.read_text(), 'queue.extended_retries==1', 'queue.extended_retries==0')
    text = replace_once(text, 'Expected initial and extended retry', 'Expected initial and legacy-ceiling retry')
    test.write_text(text)
    previous = original.SUPPORT
    try:
        original.SUPPORT = support
        return original.build(output, slot_fd)
    finally:
        original.SUPPORT = previous
