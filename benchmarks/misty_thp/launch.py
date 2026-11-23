"""Opt-in process-only THP policy, inherited by exec and owned Stockfish children.

No sysfs writes, privileged operations, allocator tuning, or bot source changes.
Default mode leaves the process policy unchanged and asserts the control state.
"""
import argparse
import ctypes
import os
import sys

def state():
    libc=ctypes.CDLL(None,use_errno=True)
    libc.prctl.argtypes=[ctypes.c_int,ctypes.c_ulong,ctypes.c_ulong,ctypes.c_ulong,ctypes.c_ulong]
    result=libc.prctl(42,0,0,0,0) # PR_GET_THP_DISABLE, Linux UAPI
    if result<0:raise OSError(ctypes.get_errno(),'PR_GET_THP_DISABLE')
    return result

def main():
    p=argparse.ArgumentParser();p.add_argument('--mode',choices=['default','off'],required=True)
    p.add_argument('command',nargs=argparse.REMAINDER);a=p.parse_args()
    assert state()==0,'Parent process has unexpected THP policy'
    if a.mode=='off':
        libc=ctypes.CDLL(None,use_errno=True)
        libc.prctl.argtypes=[ctypes.c_int,ctypes.c_ulong,ctypes.c_ulong,ctypes.c_ulong,ctypes.c_ulong]
        if libc.prctl(41,1,0,0,0):raise OSError(ctypes.get_errno(),'PR_SET_THP_DISABLE')
    assert state()==(a.mode=='off')
    cmd=a.command[1:] if a.command[:1]==['--'] else a.command
    if not cmd:raise ValueError('Missing explicit child command')
    os.execv(cmd[0],cmd)

if __name__=='__main__':main()
