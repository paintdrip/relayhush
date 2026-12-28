#!/usr/bin/env python3
"""Actual Relayhush authenticated DM Worker through isolated TURN, no mock RTC state."""
from __future__ import annotations

import argparse
import http.client
import json
import os
import secrets
import signal
import subprocess
import tempfile
import threading
import time
from pathlib import Path

import run_sfu_loopback_lab as sfu
import run_two_peer_media_lab as lab
import run_three_peer_media_lab as group
from run_sfu_loopback_lab import LabError

TURN_IP = group.SFU_ADDR
TURN_PORT = 3478
MIN_RELAY, MAX_RELAY = 50000, 50100
API_PORT = 8080


def verify_relay_signals(events, sender, expected_kind):
    seen_candidate = seen_description = False
    def verify_candidate(line):
        parts = line.removeprefix('a=').split()
        if (len(parts) < 8 or not parts[0].startswith('candidate:') or parts[1] != '1'
                or parts[2].lower() != 'udp' or parts[4] != TURN_IP or parts[6:8] != ['typ','relay']):
            raise LabError('FAIL_DM_NON_RELAY_SIGNAL')
        try:
            if not MIN_RELAY <= int(parts[5]) <= MAX_RELAY:
                raise ValueError()
        except ValueError:
            raise LabError('FAIL_DM_UNEXPECTED_RELAY_PORT') from None
        if len(parts) % 2:
            raise LabError('FAIL_DM_RELAY_CANDIDATE_FORMAT')
        options = dict(zip(parts[8::2],parts[9::2]))
        if options.get('raddr','0.0.0.0') not in ('0.0.0.0','::') or options.get('rport','0') != '0':
            raise LabError('FAIL_DM_RELATED_ADDRESS_LEAK')
    for event in events:
        if event.get('sender') != sender:
            raise LabError('FAIL_DM_UNEXPECTED_SIGNAL_SENDER')
        kind, payload = event.get('kind'), event.get('payload','')
        if kind == 'candidate':
            verify_candidate(payload)
            seen_candidate = True
        elif kind == expected_kind:
            for line in payload.splitlines():
                if line.startswith('a=candidate:'):
                    verify_candidate(line)
                    seen_candidate = True
                elif line.startswith(('o=','c=','a=rtcp:')) and line.split()[-1] not in ('0.0.0.0','::'):
                    raise LabError('FAIL_DM_SDP_ADDRESS_LEAK')
            seen_description = True
        else:
            raise LabError('FAIL_DM_UNEXPECTED_SIGNAL_KIND')
    if not (seen_candidate and seen_description):
        raise LabError('FAIL_DM_RELAY_SIGNAL_EVIDENCE_INCOMPLETE')


class PriorityMonitor:
    """Pre-open and continuously drain both actual private Pulse monitors.

    Device/startup and process teardown must not consume the 2s production HTTP
    deadline. Exactly 48k mono S16 samples per role are collected only after
    the priority command, and the final bytes are checked *before* teardown.
    """
    SAMPLE_BYTES=48_000*2
    def __init__(self,root,envs,processes):
        self.root=root;self.envs=envs;self.processes=processes
        self.readers={};self.threads=[];self.ready=set();self.failed=set()
        self.buffers={r:bytearray() for r in envs};self.collecting=False
        self.lock=threading.Lock()
    def __enter__(self):
        try:
            for role,env in self.envs.items():
                proc=lab.spawn(self.processes,['pacat','--record','--raw','--rate=48000',
                               '--channels=1','--format=s16le','--device=out.monitor',
                               '--latency-msec=30'],env,self.root/role,stdout=subprocess.PIPE)
                self.readers[role]=proc
                thread=threading.Thread(target=self.read,args=(role,proc),daemon=True)
                self.threads.append(thread);thread.start()
            end=time.monotonic()+5
            while time.monotonic()<end:
                with self.lock:
                    if self.failed:break
                    if self.ready==set(self.envs):return self
                time.sleep(.01)
            raise LabError('FAIL_DM_PRIORITY_MONITOR_STARTUP')
        except BaseException:
            self.__exit__(None,None,None);raise
    def read(self,role,proc):
        try:
            while True:
                data=os.read(proc.stdout.fileno(),4096)
                if not data:break
                with self.lock:
                    self.ready.add(role)
                    if self.collecting:
                        out=self.buffers[role]
                        out.extend(data[:max(0,self.SAMPLE_BYTES-len(out))])
        except OSError:pass
        finally:
            with self.lock:self.failed.add(role)
    def capture(self,deadline,markers):
        with self.lock:
            self.collecting=True
        while time.monotonic()<deadline:
            with self.lock:
                if self.failed:raise LabError('FAIL_DM_PRIORITY_MONITOR_EOF')
                if all(len(buf)==self.SAMPLE_BYTES for buf in self.buffers.values()):
                    if ((markers/'a-route-released').is_file() or (markers/'a-deafened').is_file()
                            or (markers/'a-deafen-feedback').is_file()):
                        raise LabError('FAIL_DM_HTTP_PAUSE_EXPIRED_BEFORE_PROOF')
                    self.collecting=False
                    return {role:bytes(buf) for role,buf in self.buffers.items()}
            if (markers/'a-route-released').is_file():
                raise LabError('FAIL_DM_HTTP_RESPONSE_RELEASED_DURING_CAPTURE')
            time.sleep(.005)
        raise LabError('FAIL_DM_HTTP_PAUSE_EXPIRED_BEFORE_PCM_COMPLETE')
    def __exit__(self,*_):
        for proc in self.readers.values():
            sfu.terminate_group(proc)
            if proc in self.processes:self.processes.remove(proc)
        for thread in self.threads:thread.join(timeout=3)
        for proc in self.readers.values():proc.stdout.close()

def require_mic_capture_state(root, envs, expected_active):
    # The only allowed active hardware-like capture stream in this isolated fixture is the
    # explicitly selected virtual remapped 'mic' source. Module remaps read monitor sources,
    # not mic; tone playback is not a capture stream. Never emit raw Pulse metadata.
    for role, env in envs.items():
        def pa_list(what):
            result=subprocess.run(['pactl','-f','json','list',what],env=env,cwd=root/role,
                                  stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=3,check=True)
            return json.loads(result.stdout)
        named={row['index']:row['name'] for row in pa_list('sources')}
        active_count=sum(named.get(stream.get('source'))=='mic' for stream in pa_list('source-outputs'))
        if bool(active_count) != (role in expected_active):
            raise LabError('FAIL_DM_MIC_CAPTURE_STATE_'+role.upper())


def parse_binary(path):
    candidates = set()
    for line in path.read_text().splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        package, target = row.get('package_id',''), row.get('target',{})
        if (row.get('reason') == 'compiler-artifact' and target.get('name') == 'dm_peer_media'
                and 'test' in target.get('kind',[]) and row.get('profile',{}).get('test') is True
                and ('relayhush-media@' in package or '/crates/media#' in package) and row.get('executable')):
            candidates.add(Path(row['executable']).resolve())
    if len(candidates) != 1:
        raise LabError('FAIL_DM_EXACT_TEST_BINARY')
    path = candidates.pop()
    if not path.is_file() or not os.access(path, os.X_OK):
        raise LabError('FAIL_DM_EXACT_TEST_BINARY')
    return path


def request(path, token=None, body=None, expected=200):
    c = http.client.HTTPConnection('127.0.0.1', API_PORT, timeout=3)
    headers = {'Content-Type':'application/json'}
    if token:
        headers['Authorization'] = 'Bearer '+token
    try:
        c.request('GET' if body is None else 'POST', path, body=None if body is None else json.dumps(body), headers=headers)
        res=c.getresponse()
        if res.status != expected:
            raise LabError('FAIL_DM_SERVER_RESPONSE')
        return json.loads(res.read(2*1024*1024))
    finally:
        c.close()


def run(server, cargo_json, host_inode, uid, gid, participant_mix=False, priority_deafen=False):
    group.validate_topology(host_inode)
    if uid <= 0 or gid <= 0 or not server.is_file() or not os.access(server, os.X_OK):
        raise LabError('FAIL_DM_NONROOT_OR_SERVER_BINARY')
    peer_bin=parse_binary(cargo_json)
    processes=[]
    old_umask=os.umask(0o077)
    original_spawn=lab.spawn
    def interrupted(_sig,_frame):
        raise LabError('FAIL_INTERRUPTED')
    old_signals={s:signal.signal(s,interrupted) for s in (signal.SIGINT,signal.SIGTERM)}
    def unpriv_spawn(all_processes, argv, env, cwd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, namespace=None):
        os.chown(cwd,uid,gid)
        for name in ('private.pa','client.conf'):
            p=cwd/name
            if p.is_file():
                os.chown(p,uid,gid)
        prefix=[] if namespace is None else ['ip','netns','exec','rh-'+namespace]
        prefix += ['setpriv',f'--reuid={uid}',f'--regid={gid}','--clear-groups','--no-new-privs','--']
        return original_spawn(all_processes,[*prefix,*argv],env,cwd,stdin,stdout,stderr)
    lab.spawn=unpriv_spawn
    try:
        with tempfile.TemporaryDirectory(prefix='rh-dm-',dir='/tmp') as tmp:
            root=Path(tmp)
            os.chown(root,uid,gid)
            try:
                turn_secret=secrets.token_urlsafe(36)
                env=sfu.build_env(root)|{'RELAYHUSH_TURN_URL':f'turn:{TURN_IP}:{TURN_PORT}?transport=udp','RELAYHUSH_TURN_SHARED_SECRET':turn_secret,'RELAYHUSH_BIND':f'127.0.0.1:{API_PORT}', 'RELAYHUSH_DB':str(root/'dm.sqlite')}
                server_log=root/'application-server-private.log'
                with server_log.open('wb') as log:
                    sp=unpriv_spawn(processes,[str(server)],env,root,stdout=log,stderr=subprocess.STDOUT)
                sp.rh_private_log=server_log
                sp.rh_role='APPLICATION_SERVER'
                deadline=time.monotonic()+15
                while time.monotonic()<deadline:
                    if sp.poll() is not None:
                        raise LabError('FAIL_DM_SERVER_STARTUP')
                    # No credentials on readiness request; 401 is the expected actual auth gate.
                    c=http.client.HTTPConnection('127.0.0.1', API_PORT, timeout=1)
                    try:
                        c.request('GET','/api/spaces')
                        if c.getresponse().status==401:
                            break
                    except (OSError,http.client.HTTPException):
                        pass
                    finally:
                        c.close()
                    time.sleep(0.25)
                else:
                    raise LabError('FAIL_DM_SERVER_READY')
                # Production server only binds loopback. Its explicit bridge-only relay is for HTTP signaling,
                # not media. No host route or public port is added.
                api_proxy_log=root/'api-proxy-private.log'
                with api_proxy_log.open('wb') as log:
                    proxy=unpriv_spawn(processes,['socat',f'TCP4-LISTEN:{API_PORT},bind={TURN_IP},reuseaddr,fork',
                                                  f'TCP4:127.0.0.1:{API_PORT}'],sfu.build_env(root),root,stdout=log,stderr=subprocess.STDOUT)
                proxy.rh_private_log=api_proxy_log
                proxy.rh_role='API_BRIDGE_PROXY'
                turn_cfg=root/'turn.conf'
                turn_cfg.write_text(f'listening-ip={TURN_IP}\nrelay-ip={TURN_IP}\nlistening-port={TURN_PORT}\n'
                                    f'min-port={MIN_RELAY}\nmax-port={MAX_RELAY}\nrealm=relayhush-private-lab\n'
                                    f'use-auth-secret\nstatic-auth-secret={turn_secret}\nfingerprint\nno-cli\nno-tls\nno-dtls\n'
                                    f'no-tcp-relay\nno-multicast-peers\nno-loopback-peers\nno-tcp\n'
                                    f'pidfile={root}/turn.pid\nuserdb={root}/turn.sqlite\nlog-file={root}/turn-private.log\nsimple-log\n')
                os.chown(turn_cfg,uid,gid)
                turn_log=root/'turn-stderr-private.log'
                with turn_log.open('wb') as log:
                    tp=unpriv_spawn(processes,['turnserver','-c',str(turn_cfg)],sfu.build_env(root),root,stdout=log,stderr=subprocess.STDOUT)
                tp.rh_private_log=turn_log
                tp.rh_role='TURN_SERVER'
                time.sleep(1)
                if tp.poll() is not None or proxy.poll() is not None:
                    raise LabError('FAIL_DM_PRIVATE_TURN_OR_SIGNAL_PROXY')
                # Actual authentication/friendship setup, not SQL fixture injection.
                users={r:request('/api/register',body={'name':'Lab-'+r+'-'+secrets.token_hex(4)}) for r in ('a','b','c')}
                a,b,c=(users[r] for r in ('a','b','c'))
                au,bu,cu=(i['user_id'] for i in (a,b,c))
                at,bt,ct=(i['token'] for i in (a,b,c))
                request(f'/api/dms/{bu}',at,{},403)
                request('/api/friends/request',at,{'user_id':bu})
                request('/api/friends/respond',bt,{'user_id':au,'accept':True})
                space=request(f'/api/dms/{bu}',at,{})['id']
                if request(f'/api/dms/{au}',bt,{})['id']!=space:
                    raise LabError('FAIL_DM_SPACE_IDEMPOTENCE')
                call=f'/api/spaces/{space}/call'
                request(call+'/join',ct,{},403)
                request(call+'/token',at,{},403)
                print('DM_AUTHENTICATED_FRIENDSHIP_AND_PRIVATE_DM_READY',flush=True)
                envs={r:lab.start_pulse(root,r,processes) for r in ('a','b')}
                lab.tone(root,'a',envs['a'],processes,400)
                lab.tone(root,'b',envs['b'],processes,700)
                markers=root/'markers';markers.mkdir(mode=0o700);os.chown(markers,uid,gid)
                children=[];proxies=[]
                for r, own, other in [('a',a,b),('b',b,a)]:
                    cwd=root/r
                    peer_proxy_log=cwd/'signal-proxy-private.log'
                    with peer_proxy_log.open('wb') as log:
                        cmd=(['/usr/bin/python3',str(Path(__file__).with_name('dm_route_delay_proxy.py').resolve()),'--markers',str(markers)]
                             if priority_deafen and r=='a' else
                             ['socat',f'TCP4-LISTEN:{API_PORT},bind=127.0.0.1,reuseaddr,fork',f'TCP4:{TURN_IP}:{API_PORT}'])
                        p=unpriv_spawn(processes,cmd,envs[r],cwd,stdout=log,stderr=subprocess.STDOUT,namespace=r)
                    p.rh_private_log=peer_proxy_log
                    p.rh_role='PEER_PROXY_'+r.upper()
                    proxies.append(p)
                    time.sleep(0.2)
                    if p.poll() is not None:
                        raise LabError('FAIL_DM_PEER_PROXY')
                    penv=envs[r]|{'RH_LAB_ROLE':r,'RH_LAB_URL':f'http://127.0.0.1:{API_PORT}', 'RH_LAB_TOKEN':own['token'],
                                  'RH_LAB_USER':str(own['user_id']),'RH_LAB_OTHER':str(other['user_id']),'RH_LAB_SPACE':str(space),
                                  'RH_LAB_MARKERS':str(markers)}
                    if participant_mix:penv['RH_LAB_PARTICIPANT_MIX']='1'
                    if priority_deafen:penv['RH_LAB_PRIORITY_DEAFEN']='1'
                    logpath=cwd/'worker-private.log'
                    with logpath.open('wb') as log:
                        child=unpriv_spawn(processes,[str(peer_bin),'production_dm_worker','--exact','--ignored','--test-threads=1','--nocapture'],
                                            penv,cwd,stdout=log,stderr=subprocess.STDOUT,namespace=r)
                    child.rh_private_log=logpath
                    child.rh_role='ACTUAL_WORKER_TEST_'+r.upper()
                    children.append(child)
                active=[sp,proxy,tp,*proxies,*children]
                try:
                    lab.wait_markers(markers,['a-connected','b-connected'],active,'DM_CONNECT')
                except LabError:
                    # No raw SDK/HTTP/credential logs are printed. Only known literal labels.
                    labels=('HTTP_JOIN','HTTP_ROUTE','PEER_NEW_DEVICE_UNAVAILABLE','PEER_NEW_CREDENTIALS','PEER_NEW_OTHER',
                            'PEER_TICK','HTTP_OFFER','HTTP_EVENTS','HTTP_REPLY','PEER_DRAIN','HTTP_CANDIDATE',
                            'PEER_START_TIMEOUT','PEER_START','PEER_RECEIVE_TIMEOUT','PEER_RECEIVE','ADM_ACQUIRE',
                            'ADM_PLAYOUT_ENUM','PC_CREATE','TRANSCEIVER_CREATE','ICE_BAD_MID','ICE_CANDIDATE_SANITIZE',
                            'CREATE_OFFER','OFFER_SANITIZE','OFFER_LOCAL_DESCRIPTION','REMOTE_SDP_SANITIZE',
                            'REMOTE_SDP_PARSE','REMOTE_DESCRIPTION','ANSWER_SANITIZE','CREATE_ANSWER','ANSWER_LOCAL_DESCRIPTION',
                            'REMOTE_CANDIDATE_PARSE','ADD_REMOTE_CANDIDATE','REMOTE_CANDIDATE_SANITIZE','CALLBACK_FAILED',
                            'INTENT_STOPPED','PC_TERMINAL','AUTH_SNAPSHOT_MISMATCH','PEER_AUTHORIZATION','PEER_CONNECTION_TIMEOUT')
                    for child in active:
                        code=child.poll()
                        print('DM_PROCESS_'+child.rh_role+'_RETURN_'+('RUNNING' if code is None else str(code)),flush=True)
                        with child.rh_private_log.open('rb') as log:
                            data=log.read(262144)
                        # No raw process text is echoed: only literal known patterns are classified.
                        for hint, category in ((b'running 1 test','RUST_TEST_STARTED'),(b'running 0 tests','RUST_TEST_EMPTY'),
                                               (b'Check failed','NATIVE_CHECK_FAILURE'),(b'Fatal error','NATIVE_FATAL'),
                                               (b'panicked at','RUST_PANIC'),(b'Permission denied','PERMISSION_DENIED'),
                                               (b'Address already in use','BIND_CONFLICT'),(b'error while loading shared libraries','DYNAMIC_LINKER'),
                                               (b'failed to execute','PROCESS_EXEC_FAILED'),(b'No such file or directory','FILE_NOT_FOUND'),
                                               (b'write dm marker','MARKER_WRITE'),(b'dm marker','MARKER_FAILURE'),
                                               (b'assertion failed','ASSERTION_FAILURE'),(b'Connection refused','SIGNAL_REFUSED'),
                                               (b'set_device','NATIVE_DEVICE_OPERATION'),(b'AudioDevice','NATIVE_AUDIO_DEVICE'),
                                               (b'PulseAudio','NATIVE_PULSE'),(b'ThreadChecker','NATIVE_THREAD_CHECK')):
                            if hint.lower() in data.lower():
                                print('DM_PROCESS_'+child.rh_role+'_'+category,flush=True)
                        for milestone in ('W0_TEST_ENTERED','W1_ENV_READ','W2_WORKER_CREATED','W3_CONNECTED',
                                          'W4_MIC_ENUMERATED','W5_MIC_SELECT_CONFIRMED','W6_MARKER_WRITTEN','STATUS_WAITING',
                                          'STATUS_NEGOTIATING','STATUS_CONNECTED','STATUS_SFU_REQUIRED','STATUS_STOPPED','STATUS_FAILED'):
                            if ('DM_MILESTONE_'+milestone+'\n').encode() in data:
                                print('DM_PROCESS_'+child.rh_role+'_'+milestone,flush=True)
                        for label in labels:
                            if ('DM_LAB_STAGE_'+label+'\n').encode() in data:
                                print('DM_DIAGNOSTIC_'+label,flush=True)
                        for label in ('DM_WORKER_TERMINAL_EARLY','DM_WORKER_STATUS_TIMEOUT','DM_WORKER_SPAWN',
                                      'DM_VIRTUAL_INPUT_UNAVAILABLE','DM_MIC_SELECT_NOT_CONFIRMED','DM_MIC_SELECT'):
                            if label.encode() in data:
                                print('DM_TEST_DIAGNOSTIC_'+label,flush=True)
                    turn_file=root/'turn-private.log'
                    if turn_file.is_file():
                        with turn_file.open('rb') as log:
                            data=log.read(262144).lower()
                        for hint, category in ((b'allocate','ALLOCATE_MENTION'),(b'wrong credentials','WRONG_CREDENTIALS'),
                                               (b'cannot bind','BIND_FAILURE'),(b'cannot create','CREATE_FAILURE'),
                                               (b'address already in use','BIND_CONFLICT'),(b'permission denied','PERMISSION_DENIED')):
                            if hint in data:
                                print('DM_TURN_LOG_'+category,flush=True)
                    raise
                ra=request(call+'/route',at); rb=request(call+'/route',bt)
                if (ra['route']!='relay' or rb['route']!='relay' or ra['route_epoch']!=rb['route_epoch']
                        or not ra['lease'] or not rb['lease'] or ra['lease']==rb['lease'] or len(ra['members'])!=2
                        or any(m['direct'] for m in ra['members'])):
                    raise LabError('FAIL_DM_RELAY_ROUTE_OR_LEASE')
                request(call+'/heartbeat',at,{'lease':rb['lease']},409)
                verify_relay_signals(request(call+'/events?after=0',at),bu,'answer')
                verify_relay_signals(request(call+'/events?after=0',bt),au,'offer')
                print('DM_REAL_WORKERS_CONNECTED_RELAY_ONLY_SCOPED_LEASE_AND_RELAY_CANDIDATES_VERIFIED',flush=True)
                require_mic_capture_state(root,envs,set())
                print('DM_NO_VIRTUAL_MIC_CAPTURE_BEFORE_EXPLICIT_UNMUTE_VERIFIED',flush=True)
                quiet=lab.capture(root,envs,processes)
                lab.verify_audio(quiet['a'],700,400,True);lab.verify_audio(quiet['b'],400,700,True)
                lab.mark(markers,'start-dm')
                lab.wait_markers(markers,['a-active','b-active'],active,'DM_UNMUTE')
                time.sleep(3)
                require_mic_capture_state(root,envs,{'a','b'})
                print('DM_EXPLICIT_UNMUTE_STARTS_BOTH_VIRTUAL_MIC_CAPTURES_VERIFIED',flush=True)
                pcm=lab.capture(root,envs,processes)
                lab.verify_audio(pcm['a'],700,400);lab.verify_audio(pcm['b'],400,700)
                print('DM_RELAY_DUPLEX_VIRTUAL_VOICE_VERIFIED',flush=True)
                if participant_mix:
                    from run_participant_mix_media_lab import relation
                    initial=pcm
                    def phase(name):
                        lab.mark(markers,name);lab.wait_markers(markers,[name+'-acked'],active,name)
                        time.sleep(2);require_mic_capture_state(root,envs,{'a','b'})
                        return lab.capture(root,envs,processes)
                    wrong=phase('dm-wrong-target');relation(wrong['a'],initial['a'],700,100,'DM_WRONG_PEER_IGNORED')
                    full=phase('dm-gain-full');relation(initial['a'],full['a'],700,40,'DM_SAVED_INITIAL_GAIN');relation(full['b'],initial['b'],400,100,'DM_OTHER_LISTENER_UNCHANGED')
                    for name,gain in [('dm-gain-restore',40),('dm-local-mute',0),('dm-local-unmute',40),('dm-gain-reset',100)]:
                        observed=phase(name);relation(observed['a'],full['a'],700,gain,'DM_LOCAL_'+name);relation(observed['b'],full['b'],400,100,'DM_OTHER_'+name)
                    print('DM_PARTICIPANT_LOCAL_GAIN_MUTE_RESTORE_WRONG_TARGET_AND_NO_CAPTURE_CHANGE_PASS',flush=True)
                lab.mark(markers,'dm-voice-verified')
                lab.wait_markers(markers,['a-muted'],active,'DM_MUTE')
                time.sleep(2)
                require_mic_capture_state(root,envs,{'b'})
                pcm=lab.capture(root,envs,processes)
                lab.verify_audio(pcm['a'],700,400);lab.verify_audio(pcm['b'],400,700,True)
                lab.mark(markers,'dm-mute-verified')
                lab.wait_markers(markers,['a-reactivated'],active,'DM_REACTIVATE')
                time.sleep(2)
                require_mic_capture_state(root,envs,{'a','b'})
                pcm=lab.capture(root,envs,processes)
                lab.verify_audio(pcm['a'],700,400);lab.verify_audio(pcm['b'],400,700)
                print('DM_RELAY_MUTE_AND_REACTIVATION_VERIFIED',flush=True)
                if priority_deafen:
                    # Pre-open both readers while duplex remains audible, so
                    # process creation/teardown cannot use the HTTP hold time.
                    with PriorityMonitor(root,envs,processes) as monitor:
                        lab.mark(markers,'hold-a-route')
                        lab.wait_markers(markers,['a-route-paused'],active,'DM_ROUTE_PAUSED')
                        started=time.monotonic()
                        lab.mark(markers,'dm-reactivation-verified')
                        lab.wait_markers(markers,['a-deafen-queued'],active,'DM_PRIORITY_DEAFEN_QUEUED')
                        time.sleep(.20)
                        try:
                            require_mic_capture_state(root,envs,{'b'})
                            pcm=monitor.capture(started+1.80,markers)
                            # The full actual one-second PCM cell for both
                            # roles completed while the HTTP response and
                            # worker acknowledgment were still withheld.
                            elapsed=(time.monotonic()-started)*1000
                        finally:
                            lab.mark(markers,'release-a-route')
                        # Analyze the completed private bytes after release;
                        # they were sampled and sealed before it.
                        lab.verify_audio(pcm['a'],700,400,True)
                        lab.verify_audio(pcm['b'],400,700,True)
                        print('DM_PRIORITY_DEAFEN_REAL_DUPLEX_SILENCE_AND_MIC_STOP_BEFORE_HTTP_RESPONSE_PASS '
                              f'full_pcm_cell_completed_ms={elapsed:.0f}',flush=True)
                else:
                    lab.mark(markers,'dm-reactivation-verified')
                lab.wait_markers(markers,['a-deafened'],active,'DM_DEAFEN')
                if priority_deafen:
                    lab.wait_markers(markers,['a-deafen-feedback','a-route-released'],active,'DM_PRIORITY_DEAFEN_FEEDBACK')
                time.sleep(2)
                require_mic_capture_state(root,envs,{'b'})
                pcm=lab.capture(root,envs,processes)
                lab.verify_audio(pcm['a'],700,400,True);lab.verify_audio(pcm['b'],400,700,True)
                lab.mark(markers,'dm-deafen-verified')
                lab.wait_markers(markers,['a-undeafen-requested'],active,'DM_UNDEAFEN')
                if priority_deafen:lab.wait_markers(markers,['a-undeafen-feedback'],active,'DM_UNDEAFEN_FEEDBACK')
                time.sleep(2)
                require_mic_capture_state(root,envs,{'b'})
                pcm=lab.capture(root,envs,processes)
                lab.verify_audio(pcm['a'],700,400);lab.verify_audio(pcm['b'],400,700,True)
                lab.mark(markers,'dm-undeafen-verified')
                lab.wait_markers(markers,['a-active-after-deafen'],active,'DM_UNMUTE_AFTER_DEAFEN')
                time.sleep(2)
                require_mic_capture_state(root,envs,{'a','b'})
                pcm=lab.capture(root,envs,processes)
                lab.verify_audio(pcm['a'],700,400);lab.verify_audio(pcm['b'],400,700)
                print('DM_RELAY_DEAFEN_UNDEAFEN_NO_IMPLICIT_UNMUTE_VERIFIED',flush=True)
                # Actual API revokes both workers' authorization while their virtual mic stimuli continue.
                request('/api/friends/remove',at,{'user_id':bu})
                request(call+'/route',at,expected=403);request(call+'/route',bt,expected=403)
                lab.mark(markers,'dm-revoked')
                lab.wait_markers(markers,['a-revoked','b-revoked'],active,'DM_REVOKE')
                time.sleep(2)
                require_mic_capture_state(root,envs,set())
                pcm=lab.capture(root,envs,processes)
                lab.verify_audio(pcm['a'],700,400,True);lab.verify_audio(pcm['b'],400,700,True)
                print('DM_ACTUAL_FRIENDSHIP_REVOCATION_AND_MEDIA_SILENCE_VERIFIED',flush=True)
                lab.mark(markers,'dm-silence-verified')
                if any(c.wait(timeout=15)!=0 for c in children):
                    raise LabError('FAIL_DM_WORKER_TEST_RESULT')
            finally:
                for sig in old_signals:
                    signal.signal(sig,signal.SIG_IGN)
                for p in reversed(processes):
                    sfu.terminate_group(p)
        print('DM_MEDIA_PASS (actual application server and Worker, isolated relay-only TURN, virtual audio; teardown complete)',flush=True)
    finally:
        lab.spawn=original_spawn
        os.umask(old_umask)
        for sig,handler in old_signals.items():
            signal.signal(sig,handler)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--server',type=Path,required=True)
    parser.add_argument('--cargo-json',type=Path,required=True)
    parser.add_argument('--host-netns-inode',type=int,required=True)
    parser.add_argument('--uid',type=int,required=True)
    parser.add_argument('--gid',type=int,required=True)
    parser.add_argument('--participant-mix',action='store_true')
    parser.add_argument('--priority-deafen',action='store_true')
    args=parser.parse_args()
    try:
        run(args.server,args.cargo_json,args.host_netns_inode,args.uid,args.gid,args.participant_mix,args.priority_deafen)
    except LabError as e:
        print(str(e),flush=True);return 1
    except (OSError,ValueError,KeyError,subprocess.SubprocessError,http.client.HTTPException):
        print('FAIL_DM_PRIVATE_RUNTIME',flush=True);return 1
    return 0


if __name__=='__main__':
    raise SystemExit(main())
