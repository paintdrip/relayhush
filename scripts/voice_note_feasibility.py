#!/usr/bin/env python3
"""Offline, synthetic-only stage-13 estimate; never part of Relayhush runtime.

Loads the host's existing libopus only. No microphone, speaker, network,
speech recognition, real note, user path, model, or downloaded dependency.
The in-memory SQLite fixture is not the production server or a TLS benchmark.
"""
import ctypes as C
import ctypes.util
import json
import random
import sqlite3
import struct
import sys
import time

RATE = 16000
FRAME = 320
FPS = RATE // FRAME

class UnsupportedPlatform(RuntimeError):
    """The measured Linux codec/RSS probe is not a Windows or macOS measurement."""


def require_linux():
    if sys.platform != 'linux':
        raise UnsupportedPlatform('voice-note feasibility requires Linux host codec and ru_maxrss')


def budget(seconds=60, members=8, bitrate=24000):
    if not (type(seconds) is int and 1 <= seconds <= 60 and
            type(members) is int and 1 <= members <= 100 and
            bitrate in (16000, 24000, 32000)):
        raise ValueError('bounded scenario only')
    payload = seconds * bitrate // 8
    return {'payload_bytes': payload, 'framed_bytes': payload + seconds * FPS * 2,
            'pcm16_bytes': RATE * 2 * seconds,
            'recipient_payload_bytes': payload * (members - 1)}


def codec():
    require_linux()
    path = ctypes.util.find_library('opus')
    if not path:
        raise RuntimeError('system libopus unavailable; do not download automatically')
    lib = C.CDLL(path)
    ptr = C.c_void_p
    i16 = C.POINTER(C.c_int16)
    u8 = C.POINTER(C.c_ubyte)
    error = C.POINTER(C.c_int)
    signatures = [
        ('opus_get_version_string', [], C.c_char_p),
        ('opus_encoder_create', [C.c_int32, C.c_int, C.c_int, error], ptr),
        ('opus_encoder_ctl', [ptr, C.c_int], C.c_int),
        ('opus_encode', [ptr, i16, C.c_int, u8, C.c_int32], C.c_int32),
        ('opus_encoder_destroy', [ptr], None),
        ('opus_decoder_create', [C.c_int32, C.c_int, error], ptr),
        ('opus_decode', [ptr, u8, C.c_int32, i16, C.c_int, C.c_int], C.c_int),
        ('opus_decoder_destroy', [ptr], None),
    ]
    for name,args,result in signatures:
        f=getattr(lib,name)
        f.argtypes=args
        f.restype=result
    return lib


def rss_kib():
    # Linux process-only high water; no access to other process data.
    require_linux()
    import resource
    return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss


def probe(seconds=60,repetitions=3):
    require_linux()
    budget(seconds)
    if type(repetitions) is not int or not 1<=repetitions<=5:
        raise ValueError('bounded repeat count')
    idle_cpu = time.process_time()
    time.sleep(.2)
    idle_cpu = time.process_time() - idle_cpu
    baseline_rss = rss_kib()
    lib = codec()
    # Deterministic non-speech noise with quiet/loud envelope. All source
    # creation is excluded from codec timing, repeated without files.
    rng=random.Random(13)
    source=[]
    for frame in range(FPS):
        limit=500 if frame%7==0 else 6000
        source.append((C.c_int16*FRAME)(*(rng.randrange(-limit,limit) for _ in range(FRAME))))
    enc_rows=[];dec_rows=[];bytes_witness=None;energy=0
    for _ in range(repetitions):
        e=C.c_int()
        enc=lib.opus_encoder_create(RATE,1,2048,C.byref(e)) # OPUS_APPLICATION_VOIP
        if not enc or e.value:
            raise RuntimeError('encoder initialization failed')
        try:
            # OPUS_SET_BITRATE(24000), OPUS_SET_VBR(0), OPUS_SET_COMPLEXITY(5)
            for request,value in [(4002,24000),(4006,0),(4010,5)]:
                if lib.opus_encoder_ctl(enc,request,C.c_int(value)):
                    raise RuntimeError('encoder configuration failed')
            out=(C.c_ubyte*1275)()
            packets=[]
            cpu=time.process_time();wall=time.perf_counter()
            for index in range(seconds*FPS):
                length=lib.opus_encode(enc,source[index%FPS],FRAME,out,len(out))
                if not 0<length<=len(out):
                    raise RuntimeError('encoding failed')
                packets.append(bytes(out[:length]))
            enc_rows.append({'cpu_s':time.process_time()-cpu,'wall_s':time.perf_counter()-wall})
        finally:
            lib.opus_encoder_destroy(enc)
        dec=lib.opus_decoder_create(RATE,1,C.byref(e))
        if not dec or e.value:
            raise RuntimeError('decoder initialization failed')
        try:
            decoded=(C.c_int16*FRAME)()
            decoded_samples=0
            cpu=time.process_time();wall=time.perf_counter()
            for packet in packets:
                data=(C.c_ubyte*len(packet)).from_buffer_copy(packet)
                got=lib.opus_decode(dec,data,len(data),decoded,FRAME,0)
                if got!=FRAME:
                    raise RuntimeError('decoded duration mismatch')
                decoded_samples+=got
            dec_rows.append({'cpu_s':time.process_time()-cpu,'wall_s':time.perf_counter()-wall})
            energy=sum(int(v)*int(v) for v in decoded)
        finally:
            lib.opus_decoder_destroy(dec)
        # This is synthetic length-prefixed raw data, NOT an Ogg container or
        # wire format. Use it only to size one bounded SQLite BLOB round trip.
        framed=b''.join(struct.pack('>H',len(p))+p for p in packets)
        if bytes_witness is not None and bytes_witness != len(framed):
            raise RuntimeError('unexpected packet budget drift')
        bytes_witness=len(framed)
    db=sqlite3.connect(':memory:')
    db.execute('CREATE TABLE synthetic_note(id INTEGER PRIMARY KEY, audio BLOB NOT NULL)')
    cpu=time.process_time();wall=time.perf_counter()
    for i in range(10):
        db.execute('INSERT INTO synthetic_note VALUES(?,?)',(i,framed))
    db.commit()
    for i in range(10):
        if db.execute('SELECT audio FROM synthetic_note WHERE id=?',(i,)).fetchone()[0]!=framed:
            raise RuntimeError('BLOB round trip changed')
    db_cpu=time.process_time()-cpu;db_wall=time.perf_counter()-wall
    db.close()
    return {'codec':lib.opus_get_version_string().decode('ascii'),'seconds':seconds,
            'repetitions':repetitions,'frames':len(packets),'payload_bytes':sum(map(len,packets)),
            'decoded_samples':decoded_samples,'output_energy':energy,
            'stored_and_retrieved_bytes':len(framed),'encode':enc_rows,'decode':dec_rows,
            'idle_200ms_cpu_s':idle_cpu,'probe_baseline_hwm_kib':baseline_rss,
            'probe_peak_hwm_kib':rss_kib(),'sqlite_10_rows_cpu_s':db_cpu,
            'sqlite_10_rows_wall_s':db_wall,'wire_or_real_app_measurement':False}


if __name__=='__main__':
    print(json.dumps({'budget':budget(),'probe':probe()},indent=2))
