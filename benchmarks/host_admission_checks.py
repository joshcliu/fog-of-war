"""Small fail-closed checks for an experiment-launch gate, run under its lock."""
from benchmarks.host_admission import assess, cpu_ticks, pressure


def run(spec):
    cpus = [126, 127]
    text = 'cpu126 1 2 3 80 4 5 2 3 9 9\ncpu127 1 2 3 80 4 5 2 3 9 9\n'
    assert cpu_ticks(text, cpus) == {126: (100, 80), 127: (100, 80)}
    before = dict(ticks={cpu: (100, 80) for cpu in cpus})
    good = dict(ticks={cpu: (200, 170) for cpu in cpus},
                load1=1., cpuPressure=0., memoryPressure=0.)
    assert assess(before, good, cpus, 256, spec)['eligible']
    # A single contended pinned CPU must veto a globally quiet host.
    bad = dict(good, ticks={126: (200, 100), 127: (200, 180)})
    assert not assess(before, bad, cpus, 256, spec)['eligible']
    for field, value in [('load1', 512.), ('cpuPressure', 50.), ('memoryPressure', 5.)]:
        assert not assess(before, dict(good, **{field: value}), cpus, 256, spec)['eligible']
    for fn in [lambda: cpu_ticks(text, [126, 128]),
               lambda: pressure('some avg10=nan avg60=0 total=0', 'some'),
               lambda: assess(before, dict(good, ticks=before['ticks']), cpus, 256, spec)]:
        try:
            fn()
        except (ValueError, KeyError):
            pass
        else:
            raise AssertionError('Bad host telemetry was admitted')
    assert pressure('some avg10=1.25 avg60=0 total=0\nfull avg10=0.25 avg60=0 total=0', 'full') == .25
    return dict(passed=True, checks=10, engineWork=False)
