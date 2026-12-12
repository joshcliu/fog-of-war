"""Bounded process supervision and atomic, current-turn move publication.

The supervisor does no game-tree work. It stops the entire owned worker process
group before returning; the next own turn resumes that same private state.
"""
import ctypes
import hashlib
import json
import os
from pathlib import Path
import select
import signal
import socket
import subprocess
import time

MAX_PACKET=65536

def parent_death_signal(expected_parent):
    libc=ctypes.CDLL(None,use_errno=True)
    if libc.prctl(1,signal.SIGKILL,0,0,0): # PR_SET_PDEATHSIG, own process only
        raise OSError(ctypes.get_errno(),'PR_SET_PDEATHSIG')
    if os.getppid()!=expected_parent:os._exit(125)

def send(sock,value):
    data=json.dumps(value,separators=(',',':')).encode()
    if len(data)>MAX_PACKET:raise ValueError('IPC packet exceeds declared bound')
    try:
        assert sock.send(data)==len(data)
        return True
    except BlockingIOError:
        return False # A full mailbox never stalls search. Earlier completed packets survive.

def receive(sock):
    data,_,flags,_=sock.recvmsg(MAX_PACKET)
    if not data:raise EOFError('Worker socket closed')
    if flags & socket.MSG_TRUNC:raise ValueError('Truncated IPC packet')
    value=json.loads(data)
    if not isinstance(value,dict):raise ValueError('Invalid IPC packet')
    return value

def process_state(pid):
    text=(Path('/proc')/str(pid)/'stat').read_text()
    after=text.rsplit(')',1)[1].split()
    pages=(Path('/proc')/str(pid)/'statm').read_text().split()
    return dict(state=after[0],group=int(after[2]),cpuTicks=int(after[11])+int(after[12]),startTicks=int(after[19]),
                virtualBytes=int(pages[0])*os.sysconf('SC_PAGE_SIZE'),residentBytes=int(pages[1])*os.sysconf('SC_PAGE_SIZE'))

def owned_processes(root):
    todo=[root];result={}
    while todo:
        pid=todo.pop()
        if pid in result:continue
        try:
            result[pid]=process_state(pid)
            todo.extend(int(n) for n in (Path('/proc')/str(pid)/'task'/str(pid)/'children').read_text().split())
        except FileNotFoundError:continue
    return result

class Supervisor:
    def __init__(self,command,*,startup_timeout=14.):
        self.socket,child=socket.socketpair(socket.AF_UNIX,socket.SOCK_DGRAM)
        self.socket.setblocking(False)
        self.turn=0;self.previous_move=None;self.token=hashlib.sha256(b'supervised-misty-v1').hexdigest()
        self.closed=False;self.stopped=False;self.stale_packets=0
        self.process=subprocess.Popen([*map(str,command),'--fd',str(child.fileno()),'--parent-pid',str(os.getpid())],
            pass_fds=(child.fileno(),),stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
            start_new_session=True)
        child.close()
        try:
            end=time.monotonic()+startup_timeout
            if not select.select([self.socket],[],[],max(0.,end-time.monotonic()))[0]:raise TimeoutError('Worker initialization deadline')
            ready=receive(self.socket)
            if ready.get('type')!='ready':raise RuntimeError('Worker failed initialization: '+str(ready))
            self.stop(min(end,time.monotonic()+.1))
        except BaseException:
            self.close();raise

    def stop(self,end):
        if self.process.poll() is not None:raise RuntimeError('Worker exited')
        os.killpg(self.process.pid,signal.SIGSTOP)
        while True:
            states=owned_processes(self.process.pid)
            if self.process.pid in states and all(s['group']==self.process.pid and s['state'] in ('T','t','Z') for s in states.values()):
                self.stopped=True;return states
            if any(s['group']!=self.process.pid for s in states.values()):raise RuntimeError('Owned child escaped worker group')
            if time.monotonic()>=end:raise TimeoutError('Could not verify stopped worker within reserve')
            time.sleep(.0005)

    def play(self,observations,clock,increment,legal,ply,allowance,*,extra=None):
        if not self.stopped:raise RuntimeError('Worker not stopped before new turn')
        if not legal:raise ValueError('Empty private legal set')
        start=time.monotonic();end=start+allowance
        # 40 ms for verified suspension; 10 ms for the supervisor's output.
        if allowance<0:raise ValueError('Negative turn allowance')
        self.turn+=1
        payload=dict(turn=self.turn,observations=observations,previousMove=self.previous_move,
                     clock=clock,increment=increment,ply=ply,deadline=end)
        self.token=hashlib.sha256(bytes.fromhex(self.token)+json.dumps(payload,sort_keys=True).encode()).hexdigest()
        payload.update(type='turn',token=self.token)
        if extra:payload['fixture']=extra
        if not send(self.socket,payload):raise RuntimeError('Worker request mailbox full')
        if allowance<.06:
            # Queue this exact private transition, but do not wake a worker when
            # there is insufficient time to stop it again. Later requests carry
            # the actual move, so every queued transition remains reconstructible.
            chosen=min(legal);self.previous_move=chosen
            return chosen,dict(ply=ply,move=chosen,source='emergency',decisionSeconds=time.monotonic()-start,
                budgetSeconds=allowance,token=self.token,turn=self.turn,stoppedProcesses=owned_processes(self.process.pid),
                discardedStalePackets=0,packetCount=0,checkpoint=None,workerComplete=False,lowClock=True)
        os.killpg(self.process.pid,signal.SIGCONT);self.stopped=False
        chosen=min(legal);kind='emergency';latest=None;completed=None;discarded=0;packets=0
        try:
            while time.monotonic()<end-.04:
                if self.process.poll() is not None:raise RuntimeError('Worker exited during turn')
                if not select.select([self.socket],[],[],max(0.,end-.04-time.monotonic()))[0]:break
                message=receive(self.socket);packets+=1
                if packets>4096:raise RuntimeError('Worker message count exceeds bound')
                if message.get('turn')!=self.turn or message.get('token')!=self.token:
                    discarded+=1;continue
                if message.get('type')=='error':raise RuntimeError('Worker error: '+str(message.get('error')))
                if message.get('ply')!=ply:raise RuntimeError('Checkpoint from wrong private ply')
                if message.get('move') not in legal:raise RuntimeError('Checkpoint move is not privately legal')
                if message.get('type') not in ('checkpoint','done'):raise RuntimeError('Unexpected worker message')
                if message['type']=='done':
                    completed=message
                    # Deadline handling in the old controller may have no fully
                    # extracted move, even though an earlier policy was complete.
                    # A current completed policy must survive that emergency.
                    if message.get('worker',{}).get('source')!='emergency' or latest is None:
                        chosen=message['move'];latest=message
                        kind='emergency' if message.get('worker',{}).get('source')=='emergency' else 'complete'
                    break
                chosen=message['move'];latest=message;kind='supervisor_checkpoint'
            stopped=self.stop(end-.01)
        except BaseException:
            self.close();raise
        self.previous_move=chosen;self.stale_packets+=discarded
        row=dict(ply=ply,move=chosen,source=kind,decisionSeconds=time.monotonic()-start,budgetSeconds=allowance,
            token=self.token,turn=self.turn,stoppedProcesses=stopped,discardedStalePackets=discarded,
            packetCount=packets,checkpoint=latest,workerComplete=completed is not None)
        return chosen,row

    def close(self):
        if self.closed:return
        self.closed=True
        try:os.killpg(self.process.pid,signal.SIGKILL)
        except ProcessLookupError:pass
        self.process.wait(timeout=3)
        self.socket.close()
