"""Read-only, bounded witnesses for the private three-peer lab; print no keys/IDs or PCM."""
import hashlib
import hmac
import http.client
import json
import re
import time
from run_sfu_loopback_lab import LabError, encode_segment


def scope(call):
    match=re.fullmatch(r'/api/spaces/([1-9][0-9]{0,17})/call', call)
    if not match:
        raise LabError('FAIL_MIX_DIAGNOSTIC_SCOPE')
    return 'space-'+match[1]


class ParticipantWitness:
    """Room-specific grant to the ephemeral SFU created by this one contained fixture."""
    def __init__(self, credentials, port, call, accounts):
        if not isinstance(port,int) or not 1024<=port<=65535 or set(accounts)!= {'a','b'}:
            raise LabError('FAIL_MIX_DIAGNOSTIC_SCOPE')
        self.creds,self.port,self.room=credentials,port,scope(call)
        self.known={role:'user-'+str(int(row['user_id'])) for role,row in accounts.items()}
        self.first={}

    def _grant(self,now):
        enc=lambda data:encode_segment(json.dumps(data,separators=(',',':')).encode())
        msg=enc({'alg':'HS256','typ':'JWT'})+'.'+enc({'iss':self.creds.key,'nbf':now-2,'exp':now+15,
            'video':{'room':self.room,'roomAdmin':True}})
        return msg+'.'+encode_segment(hmac.new(self.creds.secret.encode(),msg.encode(),hashlib.sha256).digest())

    def summary(self, rows):
        if not isinstance(rows,list) or len(rows)>6:
            raise LabError('FAIL_MIX_DIAGNOSTIC_RESPONSE')
        out={}
        for role,identity in self.known.items():
            peers=[p for p in rows if isinstance(p,dict) and p.get('identity')==identity]
            if len(peers)>1:
                raise LabError('FAIL_MIX_DIAGNOSTIC_RESPONSE')
            participant=peers[0] if peers else {}
            tracks=participant.get('tracks',[])
            if not isinstance(tracks,list) or len(tracks)>8:
                raise LabError('FAIL_MIX_DIAGNOSTIC_RESPONSE')
            mic=[t for t in tracks if isinstance(t,dict) and t.get('source') in ('MICROPHONE',2)]
            if any(not isinstance(t.get('sid'),str) or not 0<len(t['sid'])<=128
                   or type(t.get('muted',False)) is not bool for t in mic):
                raise LabError('FAIL_MIX_DIAGNOSTIC_RESPONSE')
            ids=frozenset(t['sid'] for t in mic)
            if ids:self.first.setdefault(role,ids)
            out[role]=(int(participant.get('state') in ('ACTIVE',2)),len(mic),
                       sum(t.get('muted',False) for t in mic),int(bool(ids and ids!=self.first[role])))
        return out

    def focused_snapshot(self, accounts):
        # Diagnostic-only exact authenticated identity/lease and publication
        # snapshots. Keep the ID-bearing reply in memory, never log it.
        from gui_sender_focused import exact_scope
        conn=http.client.HTTPConnection('127.0.0.1',self.port,timeout=2)
        try:
            conn.request('POST','/twirp/livekit.RoomService/ListParticipants',json.dumps({'room':self.room}),
                         {'Content-Type':'application/json','Authorization':'Bearer '+self._grant(int(time.time()))})
            res=conn.getresponse();data=res.read(32769)
            if res.status!=200 or len(data)>32768:return None
            return exact_scope(json.loads(data)['participants'],accounts)
        except (OSError,ValueError,TypeError,KeyError,http.client.HTTPException):
            return None
        finally:
            conn.close()

    def snapshot(self):
        conn=http.client.HTTPConnection('127.0.0.1',self.port,timeout=2)
        try:
            conn.request('POST','/twirp/livekit.RoomService/ListParticipants',json.dumps({'room':self.room}),
                         {'Content-Type':'application/json','Authorization':'Bearer '+self._grant(int(time.time()))})
            res=conn.getresponse();data=res.read(32769)
            if res.status!=200 or len(data)>32768:
                raise LabError('FAIL_MIX_DIAGNOSTIC_LOCAL_ROOM_STATUS_'+str(res.status))
            return self.summary(json.loads(data)['participants'])
        except (OSError,ValueError,TypeError,KeyError,http.client.HTTPException):
            raise LabError('FAIL_MIX_DIAGNOSTIC_LOCAL_ROOM_RESPONSE') from None
        finally:
            conn.close()


def private_source_levels(sources, outputs, pid):
    """Integer percent only for named virtual mic/its exact app stream; -1 is unknown."""
    def level(row):
        val=row.get('volume')
        if not isinstance(val,dict) or not val:return -1
        data=[v.get('value') if isinstance(v,dict) else None for v in val.values()]
        if any(type(n) is not int or not 0<=n<=4*65536 for n in data):return -1
        return round(max(data)*100/65536)
    mic=[r for r in sources if r.get('name')=='mic']
    if len(mic)!=1:return -1,-1,-1
    stream=[r for r in outputs if r.get('source')==mic[0].get('index') and
            str((r.get('properties') or {}).get('application.process.id',''))==str(pid)]
    mute=mic[0].get('mute')
    flag=1 if mute is True or mute=='yes' else 0 if mute is False or mute=='no' else -1
    return flag,level(mic[0]),level(stream[0]) if len(stream)==1 else -1


def validated_receiver_stats(data):
    limits={'pub':(0,2),'sub':(0,1),'muted':(0,1),'enabled':(0,1),'same':(0,1),'packets':(-1,100000000),
            'bytes':(-1,100000000),'duration_ms':(-1,4000),'rms_ppm':(-1,1000000),'concealed':(-1,100000000),
            'inserted':(-1,100000000),'removed':(-1,100000000),'emitted':(-1,100000000)}
    if not isinstance(data,dict) or set(data)!= {'a','b'}:raise LabError('FAIL_MIX_COUNTER_WITNESS_SCOPE')
    for row in data.values():
        if not isinstance(row,dict) or set(row)!=set(limits) or any(type(row[k]) is not int or
            not lo<=row[k]<=hi for k,(lo,hi) in limits.items()):
            raise LabError('FAIL_MIX_COUNTER_WITNESS_SCHEMA')
    return data

def validated_decoder_bands(data):
    if not isinstance(data,dict) or set(data)!={'a','b'}:raise LabError('FAIL_MIX_DECODER_BAND_SCOPE')
    for row in data.values():
        if row is None:continue
        if not isinstance(row,list) or len(row)!=7 or any(type(n) is not int or not 0<=n<=32768 for n in row[:6]) or type(row[6]) is not int or not 0<=row[6]<=6000:
            raise LabError('FAIL_MIX_DECODER_BAND_SCHEMA')
    return data
