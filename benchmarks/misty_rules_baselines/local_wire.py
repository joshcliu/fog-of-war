"""Same qualified Mac parent plus passive stop/work telemetry; cost stays off."""
import sys
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def main():
    from benchmarks.misty_information_cost import wire_telemetry, local_wire_v3
    from benchmarks.misty_rules_baselines.telemetry import observed_controller
    original = wire_telemetry.audited_controller

    def factory(parent, enabled):
        assert not enabled, 'Rules baseline study must use the unchanged parent'
        return observed_controller(original(parent, enabled))

    with patch.object(wire_telemetry, 'audited_controller', factory):
        local_wire_v3.main()


if __name__ == '__main__':
    main()
