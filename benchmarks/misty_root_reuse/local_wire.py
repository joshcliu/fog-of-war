"""Mac diagnostic entry point; original wire loop and portable RSS telemetry."""
import argparse
from dataclasses import asdict
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    if sys.platform != 'darwin': raise ValueError('Mac diagnostic only')
    p = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    p.add_argument('--arm', choices=('parent', 'reuse'), required=True)
    a, rest = p.parse_known_args()
    from benchmarks.misty_deadline_contract import adapter
    from benchmarks.misty_resolve_throughout.configuration import configure
    from benchmarks.misty_hidden_captor.integration import portable_read
    from benchmarks.misty_idle_budget.policy import Controller as Parent
    from benchmarks.misty_root_reuse.policy import Controller

    class Audited(Controller):
        def __init__(self, *args, **kwargs): super().__init__(*args, root_reuse=True, **kwargs)

        def play(self, *args, **kwargs):
            prior = self.forecast
            move, row = super().play(*args, **kwargs)
            report = row['rootReuse']
            if report.get('applied'):
                assert prior is not None
                proof = asdict(prior)
                keys = set(report['carried'])
                proof['paths'] = [path for path in proof['paths'] if path['fen'] in keys and path['mass'] > 0]
                row['rootReuseProof'] = proof
            return move, row

    adapter.Controller = Audited if a.arm == 'reuse' else Parent
    adapter.configure = lambda sf: configure(sf, enabled=True)
    sys.argv = [adapter.__file__, *rest]
    with patch.object(Path, 'read_text', portable_read): adapter.main()


if __name__ == '__main__': main()
