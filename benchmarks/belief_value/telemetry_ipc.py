"""Same private capture, with parent-owned persistence instead of exit buffering."""
import hashlib
import importlib.util
import json
from pathlib import Path
import time

here=Path(__file__).resolve().parent
def load(name,path):
    spec=importlib.util.spec_from_file_location(name,path)
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);return module
original=load('_frozen_ipc_capture',here/'telemetry.py')
transport=load('_private_ipc_transport',here/'ipc.py')


def install(module,path,seed,count=256):
    constructor=module.Controller
    sender=transport.Sender(path)
    def logged_controller(*args,**kwargs):
        controller=constructor(*args,**kwargs)
        original_play,original_close=controller.play,controller.close
        def play(observations,clock,increment,fixed_iterations=None):
            started=time.monotonic()
            move,row=original_play(observations,clock,increment,fixed_iterations)
            if move is None:return move,row
            began=time.monotonic();cpu_began=time.process_time()
            private=original.capture(controller,row,observations,seed,count)
            private['captureSeconds']=time.monotonic()-began
            encoded=json.dumps(private,separators=(',',':'),allow_nan=False).encode()
            checksum=hashlib.sha256(encoded).hexdigest()
            sender.append(encoded+b'\n')
            row['beliefLogging']=dict(version=1,bytes=len(encoded)+1,
                seconds=time.monotonic()-began,cpuSeconds=time.process_time()-cpu_began,
                privateSha256=checksum,sampleSize=len(private['boards']),stateUnchanged=True,
                storage='parent-owned-unix-socket',transportBytes=sender.bytes)
            row['includingLoggingSeconds']=time.monotonic()-started
            return move,row
        def close():
            # Completed records belong to the parent before engine teardown.
            # SIGKILL also closes the socket even when this method never runs.
            try:sender.close()
            finally:original_close()
        controller.play,controller.close=play,close
        return controller
    module.Controller=logged_controller
