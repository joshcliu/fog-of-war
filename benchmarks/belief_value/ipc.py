"""Parent-owned private recorder; actor shutdown is not a persistence trigger.

Only opaque serialized telemetry crosses this local socket. The recorder does
no search, feature construction or game decisions. Actor serialization and
socket writes remain on its charged turn.
"""
import json
from pathlib import Path
import socket
import tempfile
import threading

MAX_BYTES=16*1024*1024
MAX_RECORD=256*1024


class Sender:
    def __init__(self,path,maximum_bytes=MAX_BYTES,maximum_record=MAX_RECORD):
        assert 0<maximum_bytes<=MAX_BYTES and 0<maximum_record<=MAX_RECORD
        self.maximum_bytes=maximum_bytes;self.maximum_record=maximum_record
        self.socket=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        self.socket.settimeout(2.)
        self.socket.connect(str(path))
        self.socket.settimeout(.04)
        self.bytes=0

    def append(self,record):
        assert isinstance(record,bytes) and record.endswith(b'\n')
        if len(record)>self.maximum_record or self.bytes+len(record)>self.maximum_bytes:
            raise BufferError('Private telemetry transport exceeded declared bound')
        self.socket.sendall(record)
        self.bytes+=len(record)

    def close(self):self.socket.close()


class Recorder:
    def __init__(self,path,maximum_bytes=MAX_BYTES,maximum_record=MAX_RECORD):
        self.path=Path(path);self.maximum_bytes=maximum_bytes;self.maximum_record=maximum_record
        self.temporary=tempfile.TemporaryDirectory(prefix='fow-private-')
        self.address=Path(self.temporary.name)/'s'
        self.listener=socket.socket(socket.AF_UNIX,socket.SOCK_STREAM)
        self.listener.bind(str(self.address));self.listener.listen(1);self.listener.settimeout(.2)
        self.connection=None;self.error=None;self.bytes=0;self.records=0;self.finished=False
        self.cancel=threading.Event();self.thread=threading.Thread(target=self._receive,daemon=True)
        self.handle=self.path.open('xb')
        self.thread.start()

    def _receive(self):
        try:
            while not self.cancel.is_set():
                try:self.connection,_=self.listener.accept();break
                except socket.timeout:continue
            if self.connection is None:raise RuntimeError('Private telemetry actor never connected')
            with self.connection as connection:
                connection.settimeout(.2);pending=bytearray()
                while not self.cancel.is_set():
                    try:chunk=connection.recv(65536)
                    except socket.timeout:continue
                    if not chunk:
                        if pending:raise ValueError('Incomplete final private record')
                        break
                    pending.extend(chunk)
                    while b'\n' in pending:
                        line,_,rest=pending.partition(b'\n');pending=bytearray(rest)
                        record=bytes(line)+b'\n'
                        if len(record)>self.maximum_record or self.bytes+len(record)>self.maximum_bytes:
                            raise BufferError('Private telemetry receiver exceeded declared bound')
                        json.loads(line)  # Fail on malformed data; never skip it.
                        if self.handle.write(record)!=len(record):raise OSError('Short private record write')
                        self.bytes+=len(record);self.records+=1
                    if len(pending)>=self.maximum_record:raise BufferError('Unbounded private record')
                if self.cancel.is_set():raise RuntimeError('Private recorder cancelled before EOF')
            self.handle.flush()
        except BaseException as error:self.error=error
        finally:
            self.handle.close();self.listener.close()

    def finish(self):
        assert not self.finished,'Recorder already finished'
        self.finished=True
        self.thread.join(timeout=5.5)
        timed_out=self.thread.is_alive()
        if timed_out:
            self.cancel.set()
            if self.connection is not None:
                try:self.connection.shutdown(socket.SHUT_RDWR)
                except OSError:pass
            self.thread.join(timeout=1.)
        self.temporary.cleanup()
        if timed_out:raise TimeoutError('Private recorder did not drain after actor shutdown')
        if self.error is not None:raise self.error
        return dict(records=self.records,bytes=self.bytes,complete=True,storage='parent-owned-unix-socket')
