"""Explicit deployment THP policy; never changes host-wide settings.

The research launcher is separate and remains strict. EINVAL on the initial
query is accepted only when the deployment caller explicitly opts in. It does
not prove that THP is disabled, nor identify the kernel as gVisor.
"""
import ctypes
import errno


def prctl(option, argument=0):
    libc = ctypes.CDLL(None, use_errno=True)
    libc.prctl.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong,
                          ctypes.c_ulong, ctypes.c_ulong]
    libc.prctl.restype = ctypes.c_int
    result = libc.prctl(option, argument, 0, 0, 0)
    if result < 0:
        raise OSError(ctypes.get_errno(), 'prctl option '+str(option))
    return result


def read_state():
    return prctl(42)  # PR_GET_THP_DISABLE


def disable():
    if prctl(41, 1) != 0:  # PR_SET_THP_DISABLE
        raise RuntimeError('Unexpected nonzero THP setter result')


def configure(*, allow_unsupported=False, reader=read_state, setter=disable):
    policy = 'disable-if-supported' if allow_unsupported else 'require-disabled'
    try:
        initial = reader()
    except OSError as error:
        if not allow_unsupported or error.errno != errno.EINVAL:
            raise
        return dict(policy=policy, supported=False, disabled=None,
                    initialState=None, finalState=None, errno=error.errno,
                    reason='Initial THP query unsupported; deployment opt-in')
    if initial not in (0, 1):
        raise RuntimeError('Unrecognized THP state: '+str(initial))
    if initial == 0:
        # A supported query followed by a failed setter is not the known
        # unsupported-query case. Propagate it; do not silently continue.
        setter()
    final = reader()
    if final != 1:
        raise RuntimeError('THP disable was not verified')
    return dict(policy=policy, supported=True, disabled=True,
                initialState=initial, finalState=final, errno=None,
                reason='Process-only disable verified')
