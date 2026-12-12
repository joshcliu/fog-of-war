"""Independent decoder for the explicit native belief checkpoint."""
import struct

def decode(blob):
    assert len(blob)>=16 and len(blob)<=96*1024**2 and blob[:8]==b'FOWBEL01'
    data=blob[:-8];h=0xcbf29ce484222325
    for b in data:h=((h^b)*0x100000001b3)&((1<<64)-1)
    assert h==int.from_bytes(blob[-8:],'little')
    at=8
    def read(fmt):
        nonlocal at
        size=struct.calcsize(fmt);assert at+size<=len(data)
        v=struct.unpack_from(fmt,data,at);at+=size;return v[0] if len(v)==1 else v
    def u():return read('<Q')
    def byte():return read('<B')
    def boolean():
        b=byte();assert b in (0,1);return bool(b)
    def position():
        p=dict(board=[u() for _ in range(4)],castling=u(),halfmoves=u(),fullmoves=u(),ep=byte(),white=boolean())
        assert p['ep']<=64 and p['halfmoves']<2**32 and p['fullmoves']<2**32
        assert all(((w>>(4*i))&15)<=12 for w in p['board'] for i in range(16))
        return p
    white=boolean();capacity=u();seed=u();n=u();assert 0<capacity<=262144 and n<=1000
    events=[]
    for _ in range(n):
        e=dict(own=boolean(),move=[byte(),byte(),byte()],visible=u(),masks=[u() for _ in range(12)],capture=byte()-1,landing=byte()-1)
        assert e['move'][0]<64 and e['move'][1]<64 and e['move'][2]<=6
        assert -1<=e['capture']<=63 and -1<=e['landing']<=63;events.append(e)
    transfer=u();transfer=None if transfer==2**64-1 else transfer
    endpoint=u();truncated=boolean()
    names=('generation','transitions','completions','batches','maxBatch','deadlineYields','ticket','services','oldServices','drops')
    counters={k:u() for k in names};count=u();assert count<=capacity
    output=[position() for _ in range(count)];count=u();assert count<=capacity
    pending=[]
    for _ in range(count):
        item=dict(rank=u(),endpoint=u(),position=position(),nextMove=u(),ticket=u())
        assert item['endpoint']<=n and item['nextMove']<=4096 and item['ticket']<counters['ticket']
        pending.append(item)
    assert at==len(data) and counters['maxBatch']<=32 and counters['oldServices']<=counters['services']
    assert (transfer is None and endpoint==n) or (transfer==endpoint and transfer<n)
    assert not counters['drops'] or truncated
    return dict(white=white,capacity=capacity,seed=seed,events=events,transfer=transfer,
        outputEndpoint=endpoint,truncated=truncated,counters=counters,output=output,pending=pending)
