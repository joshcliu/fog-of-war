"""An unrelated failed study need not pass, but it must be verified inactive."""
import json
from pathlib import Path


def validate_terminal(state, expected, command):
    assert expected['status'] in ('completed','failed')
    assert state['id']==expected['id']
    assert state['status']==expected['status'] and state['exitCode']==expected['exitCode']
    assert state['exitCode'] is not None
    assert command is None or state['id'].encode() not in command,'Prior worker is still live'


def terminal_absent(root, expected):
    state=json.loads((root/'results/remote-jobs'/expected['id']/'state.json').read_text())
    process=Path('/proc')/str(state['pid'])/'cmdline'
    try:command=process.read_bytes()
    except FileNotFoundError:command=None
    # Inaccessible process metadata is not evidence of absence.
    validate_terminal(state,expected,command)
