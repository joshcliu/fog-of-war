"""Private telemetry buffered until controller close, without on-turn disk I/O.

Reuses the frozen V1 capture algorithm. Snapshotting, serialization, hashing and
buffer allocation remain on the charged turn. Buffering does not grant the bot
extra search time. An interrupted process may lose its buffer; missing records
must fail the independent audit, never be silently dropped from a dataset.
"""
import hashlib
import importlib.util
import json
from pathlib import Path
import time

spec=importlib.util.spec_from_file_location('_frozen_belief_capture',Path(__file__).with_name('telemetry.py'))
original=importlib.util.module_from_spec(spec);spec.loader.exec_module(original)


class Buffer:
    MAX_BYTES=16*1024*1024

    def __init__(self,handle,maximum_bytes=MAX_BYTES):
        self.handle=handle;self.maximum_bytes=maximum_bytes;self.records=[];self.bytes=0;self.closed=False

    def append(self,record):
        assert not self.closed and isinstance(record,bytes)
        if self.bytes+len(record)>self.maximum_bytes:
            raise BufferError('Private telemetry exceeded declared memory bound')
        self.records.append(record);self.bytes+=len(record)

    def close(self):
        if self.closed:return
        self.closed=True
        try:
            for record in self.records:
                if self.handle.write(record)!=len(record):
                    raise OSError('Short private-telemetry write')
            self.handle.flush()
        finally:
            self.handle.close()
            self.records.clear()


def install(module,path,seed,count=256):
    constructor=module.Controller
    handle=path.open('xb')

    def logged_controller(*args,**kwargs):
        controller=constructor(*args,**kwargs)
        original_play,original_close=controller.play,controller.close
        buffer=Buffer(handle)

        def play(observations,clock,increment,fixed_iterations=None):
            started=time.monotonic()
            move,row=original_play(observations,clock,increment,fixed_iterations)
            if move is None:return move,row
            began=time.monotonic();cpu_began=time.process_time()
            private=original.capture(controller,row,observations,seed,count)
            private['captureSeconds']=time.monotonic()-began
            encoded=json.dumps(private,separators=(',',':'),allow_nan=False).encode()
            checksum=hashlib.sha256(encoded).hexdigest()
            buffer.append(encoded+b'\n')
            row['beliefLogging']=dict(version=1,bytes=len(encoded)+1,
                seconds=time.monotonic()-began,cpuSeconds=time.process_time()-cpu_began,
                privateSha256=checksum,sampleSize=len(private['boards']),stateUnchanged=True,
                storage='memory-until-close',bufferBytes=buffer.bytes)
            row['includingLoggingSeconds']=time.monotonic()-started
            return move,row

        def close():
            try:return original_close()
            finally:buffer.close()

        controller.play,controller.close=play,close
        return controller

    module.Controller=logged_controller
