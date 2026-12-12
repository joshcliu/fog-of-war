"""Read-only audit of the referee's real initialization boundary.

The referee owns and enforces its 15-second ready deadline. This checks the
saved wire evidence and initial clocks; it does not add a warmup or retry.
"""


def audit_startup(replay):
    assert not replay['protocol'].get('truncated'), 'Incomplete wire evidence'
    events = replay['protocol']['events']
    result = {}
    ready_times = []
    for side, letter in (('white', 'w'), ('black', 'b')):
        own = [e for e in events if e['side'] == side]
        handshakes = [e for e in own if e['direction'] == 'input'
                      and e['text'].startswith(letter + ' ')]
        ready = [e for e in own if e['direction'] == 'output' and e['text'] == 'ready']
        assert len(handshakes) == len(ready) == 1, 'Missing or repeated initialization'
        begin, end = handshakes[0]['atMs'], ready[0]['atMs']
        # The frozen referee enforces the actual timeout. Its integer timeline
        # starts at handshake send, just before initialize() starts its timer.
        assert 0 <= end - begin <= 15010, 'Initialization outside referee bound'
        assert all(e['atMs'] >= end for e in own if e['direction'] == 'output'
                   and e['text'].startswith('move ')), 'Move before readiness'
        prompts = []
        for e in own:
            if e['direction'] != 'input':
                continue
            try:
                value = float(e['text'])
            except ValueError:
                continue
            prompts.append((e, value))
        assert prompts and prompts[0][0]['atMs'] >= end
        assert prompts[0][1] == replay['timeControl']['baseSeconds'], 'Startup altered first turn clock'
        ready_times.append(end)
        result[side] = dict(readyMilliseconds=end - begin, firstClock=prompts[0][1])
    observations = [e for e in events if e['direction'] == 'input' and len(e['text']) == 64
                    and set(e['text']) <= set('?-PNBRQKpnbrqk')]
    assert observations and min(e['atMs'] for e in observations) >= max(ready_times)
    assert replay['frames'][0]['clocks'] == [replay['timeControl']['baseSeconds']] * 2
    return result


def contract_checks(replays):
    """Run under the remote compute lock before games; no bot execution."""
    import copy
    assert len(replays) == 4
    positive = [audit_startup(r) for r in replays]
    assert any(v['readyMilliseconds'] > 2000 for r in positive for v in r.values())
    cases = []
    for name in ('missing_ready', 'late_ready', 'early_move', 'early_observation', 'changed_clock'):
        replay = copy.deepcopy(replays[0])
        events = replay['protocol']['events']
        ready = next(e for e in events if e['side'] == 'white' and e['text'] == 'ready')
        if name == 'missing_ready':
            events.remove(ready)
        elif name == 'late_ready':
            ready['atMs'] = 100000
        elif name == 'early_move':
            next(e for e in events if e['side'] == 'white' and e['text'].startswith('move '))['atMs'] = 0
        elif name == 'early_observation':
            next(e for e in events if len(e['text']) == 64)['atMs'] = 0
        else:
            next(e for e in events if e['side'] == 'white' and e['text'] == '30.000000000')['text'] = '29.000000000'
        try:
            audit_startup(replay)
        except AssertionError:
            cases.append(name)
        else:
            raise AssertionError('Invalid replay accepted: ' + name)
    return dict(passed=True, validReplays=4, rejectedCases=cases, engineWork=False)
