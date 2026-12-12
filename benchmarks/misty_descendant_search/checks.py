"""Remote preflight of the actual configuration/entrypoint boundary."""
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import sys
import types
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


@dataclass(frozen=True)
class Profile:
    kluss_k: int | None = 2
    gadget_opening_plies: int = 14
    structural_carry: bool = False
    carryover_subtree: bool = False
    i_sample_size: int = 32
    unrelated: int = 987


class Checks(unittest.TestCase):
    def setUp(self):
        self.profiles = {'v1.6': Profile()}
        self.modules = patch.dict(sys.modules, {
            'fow_chess.engine_profile': types.SimpleNamespace(PROFILES=self.profiles),
            'fow_bounded': types.SimpleNamespace(),
            'fow_rust': types.SimpleNamespace(research_allocator=lambda: 'system'),
        })
        self.modules.start()
        self.addCleanup(self.modules.stop)

    def test_enabled_changes_only_expected_fields(self):
        from benchmarks.misty_descendant_search.configuration import configure
        old = self.profiles['v1.6']
        result = configure('/unused/stockfish', True)
        new = self.profiles['v1.6']
        changed = {k for k,v in asdict(old).items() if asdict(new)[k] != v}
        self.assertEqual(changed, {'gadget_opening_plies','kluss_k'})
        self.assertEqual(result['profileDelta'], {'kluss_k':[2,None]})

    def test_disabled_retains_parent_filter(self):
        from benchmarks.misty_descendant_search.configuration import configure
        configure('/unused/stockfish', False)
        self.assertEqual(self.profiles['v1.6'], Profile(gadget_opening_plies=0))

    def test_carryover_is_rejected(self):
        from benchmarks.misty_descendant_search.configuration import configure
        self.profiles['v1.6'] = Profile(carryover_subtree=True)
        with self.assertRaises(AssertionError):
            configure('/unused/stockfish', True)

    def test_actual_flag_off_exec(self):
        from benchmarks.misty_descendant_search import adapter
        flags = ['--idle-belief-budget','--resolve-throughout','--bounded','--seed','1660101']
        manifest = json.loads((ROOT/'results/sketch5-misty-system-allocator-2026-11-02-v1/installation-manifest.json').read_text())
        class Executed(BaseException):
            pass
        with patch.object(sys,'argv',['adapter.py',*flags]), patch.object(adapter.os,'execv',side_effect=Executed) as execute:
            with self.assertRaises(Executed):
                adapter.main()
            execute.assert_called_once_with(manifest['python'], [manifest['python'],str(ROOT/'benchmarks/misty_idle_budget/adapter.py'),*flags])

    def test_enabled_requires_parent_flags(self):
        from benchmarks.misty_descendant_search import adapter
        with patch.object(sys,'argv',['adapter.py','--root-descendant-search']):
            with self.assertRaises(ValueError):
                adapter.main()

    def test_enabled_installs_hook_and_delegates(self):
        from benchmarks.misty_descendant_search import adapter, configuration
        from benchmarks.misty_idle_budget import adapter as parent
        from benchmarks.misty_resolve_throughout import configuration as resolved
        flags = ['--idle-belief-budget','--resolve-throughout','--bounded',
                 '--king-guard','--deadline-contract','--coalesced-kluss']
        with patch.object(resolved, 'configure', configuration.parent_configure), \
             patch.object(parent, 'main') as delegated, \
             patch.object(sys, 'argv', ['adapter.py','--root-descendant-search',*flags]):
            adapter.main()
            delegated.assert_called_once_with()
            self.assertEqual(sys.argv[1:], flags)
            resolved.configure('/unused/stockfish', enabled=True)
            self.assertIsNone(self.profiles['v1.6'].kluss_k)


if __name__ == '__main__':
    unittest.main()
