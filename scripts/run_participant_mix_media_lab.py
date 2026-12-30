#!/usr/bin/env python3
"""Three production peers, independent receive gain/mute spectra in private netns."""
from __future__ import annotations

import argparse
import array
import math
import dataclasses
import http.client
import ipaddress
import json
import os
import secrets
import signal
import socket
import subprocess
import tempfile
import time
from pathlib import Path

import run_sfu_loopback_lab as sfu
import run_two_peer_media_lab as lab
from run_sfu_loopback_lab import LabError
from run_two_peer_media_lab import SAMPLE_RATE

BRIDGE = 'rhbr0'
ROLES = ('a', 'b', 'c')
ADDR = {'a': '192.0.2.2', 'b': '192.0.2.3', 'c': '192.0.2.4'}
SFU_ADDR = '192.0.2.1'
SUBNET = '192.0.2.0/29'


def mix_token(creds,who,stream=False):
    import base64,hashlib,hmac
    token=lab.mint_token(creds,who,False);header,body,_=token.split('.')
    payload=json.loads(sfu.decode_segment(body));payload['video']['canPublishSources']=['microphone','screen_share_audio'] if stream else ['microphone'];payload['exp']=int(time.time())+240
    msg=header+'.'+sfu.encode_segment(json.dumps(payload,separators=(',',':')).encode());return msg+'.'+sfu.encode_segment(hmac.new(creds.secret.encode(),msg.encode(),hashlib.sha256).digest())

def amplitude(data,freq):
    if len(data)<SAMPLE_RATE*2 or len(data)%2:raise LabError('FAIL_MIX_SHORT_CAPTURE')
    samples=array.array('h');samples.frombytes(data);cells=[]
    phase=2*math.pi*freq/SAMPLE_RATE
    for start in range(0,len(samples)-SAMPLE_RATE+1,SAMPLE_RATE):
        cell=samples[start:start+SAMPLE_RATE];a=sum(v*math.cos(phase*i) for i,v in enumerate(cell));b=sum(v*math.sin(phase*i) for i,v in enumerate(cell));cells.append(math.hypot(a,b)*2/len(cell))
    return sum(cells)/len(cells)

def relation(data,base,freq,percent,label):
    ref=amplitude(base,freq);actual=amplitude(data,freq);ratio=actual/max(ref,1)
    if percent==0:ok=actual<max(65,ref*.12)
    elif percent==100:ok=.58<=ratio<=1.55
    else:ok=percent/100*.5<=ratio<=percent/100*1.65
    print(f'MIX_RATIO {label} baseline={ref:.1f} actual={actual:.1f} ratio={ratio:.2f} expected_percent={percent}',flush=True)
    if not ok:
        print(f'MIX_RATIO_FAIL {label} baseline={ref:.1f} actual={actual:.1f} ratio={ratio:.2f} expected_percent={percent}',flush=True)
        raise LabError('FAIL_MIX_GAIN_'+label)

def verify_mix(data):
    # Each one-second cell must independently contain both remote spectra.
    lab.verify_audio(data, 400, 1100)
    lab.verify_audio(data, 700, 1100)


def ip_json(ns, *args):
    cmd = ['ip'] + ([] if ns is None else ['-n', ns]) + ['-j', *args]
    proc = subprocess.run(cmd, check=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=5)
    result = json.loads(proc.stdout)
    if not isinstance(result, list):
        raise LabError('FAIL_GROUP_TOPOLOGY_QUERY')
    return result


def validate_routes(ns, allowed_devs):
    for route in ip_json(ns, '-4', 'route', 'show', 'table', 'all'):
        dst = route.get('dst')
        table = route.get('table', 'main')
        if (route.get('dev') not in allowed_devs or route.get('gateway') or route.get('via') or route.get('multipath')
                or table not in ('local', 'main') or not dst or dst == 'default'):
            raise LabError('FAIL_GROUP_EXTERNAL_ROUTE')
        net = ipaddress.ip_network(dst, strict=False)
        if not (net.subnet_of(ipaddress.ip_network(SUBNET)) or net.subnet_of(ipaddress.ip_network('127.0.0.0/8'))):
            raise LabError('FAIL_GROUP_EXTERNAL_ROUTE')
    for route in ip_json(ns, '-6', 'route', 'show', 'table', 'all'):
        if route.get('dev') != 'lo' or route.get('dst') not in ('::1', '::1/128', 'ff00::/8') or route.get('gateway'):
            raise LabError('FAIL_GROUP_IPV6_ROUTE')


def validate_topology(host_inode):
    if os.geteuid() != 0:
        raise LabError('FAIL_GROUP_ORCHESTRATOR_NOT_ROOT')
    root_inode = os.stat('/proc/self/ns/net').st_ino
    inodes = {root_inode, host_inode}
    if root_inode == host_inode or host_inode <= 0:
        raise LabError('FAIL_GROUP_HOST_NAMESPACE')
    root_links = {r['ifname']: r for r in ip_json(None, '-d', 'link', 'show')}
    if set(root_links) != {'lo', BRIDGE, *('rhport-'+r for r in ROLES)}:
        raise LabError('FAIL_GROUP_BRIDGE_INTERFACE_SET')
    if root_links[BRIDGE].get('linkinfo', {}).get('info_kind') != 'bridge':
        raise LabError('FAIL_GROUP_BRIDGE_TYPE')
    root_addresses = {r['ifname']: r.get('addr_info', []) for r in ip_json(None, 'address', 'show')}
    for dev, addresses in root_addresses.items():
        tuples = {(a['family'], a['local'], a['prefixlen']) for a in addresses}
        allowed = {('inet', '127.0.0.1', 8), ('inet6', '::1', 128)} if dev == 'lo' else ({('inet', SFU_ADDR, 29)} if dev == BRIDGE else set())
        if tuples - allowed or (dev == BRIDGE and tuples != allowed):
            raise LabError('FAIL_GROUP_BRIDGE_ADDRESS')
    validate_routes(None, {'lo', BRIDGE})
    if Path('/proc/sys/net/ipv4/ip_forward').read_text().strip() != '0':
        raise LabError('FAIL_GROUP_FORWARDING')
    for r in ROLES:
        ns = 'rh-'+r
        inode = os.stat('/run/netns/'+ns).st_ino
        if inode in inodes:
            raise LabError('FAIL_GROUP_NETNS_INODE')
        inodes.add(inode)
        port = root_links['rhport-'+r]
        if port.get('master') != BRIDGE or port.get('linkinfo', {}).get('info_kind') != 'veth' or 'UP' not in port.get('flags', []):
            raise LabError('FAIL_GROUP_BRIDGE_PORT')
        peer_links = {p['ifname']: p for p in ip_json(ns, '-d', 'link', 'show')}
        if set(peer_links) != {'lo', 'rhpeer0'}:
            raise LabError('FAIL_GROUP_PEER_INTERFACE_SET')
        peer = peer_links['rhpeer0']
        if (peer.get('linkinfo', {}).get('info_kind') != 'veth' or peer.get('master') is not None
                or peer.get('link_index') != port.get('ifindex') or port.get('link_index') != peer.get('ifindex')
                or 'UP' not in peer.get('flags', [])):
            raise LabError('FAIL_GROUP_VETH_PAIR')
        for entry in ip_json(ns, 'address', 'show'):
            tuples = {(a['family'], a['local'], a['prefixlen']) for a in entry.get('addr_info', [])}
            if entry['ifname'] == 'rhpeer0' and tuples != {('inet', ADDR[r], 29)}:
                raise LabError('FAIL_GROUP_PEER_ADDRESS')
            if entry['ifname'] == 'lo' and not tuples <= {('inet', '127.0.0.1', 8), ('inet6', '::1', 128)}:
                raise LabError('FAIL_GROUP_LOOPBACK_ADDRESS')
        validate_routes(ns, {'lo', 'rhpeer0'})
    print('GROUP_TOPOLOGY_VERIFIED (SFU and three independent private client network namespaces, isolated non-uplink veth bridge)', flush=True)


def parse_binary(path):
    candidates = set()
    for line in path.read_text().splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        package, target = row.get('package_id', ''), row.get('target', {})
        if (row.get('reason') == 'compiler-artifact' and target.get('name') == 'participant_mix_media'
                and 'test' in target.get('kind', []) and row.get('profile', {}).get('test') is True
                and ('relayhush-media@' in package or '/crates/media#' in package) and row.get('executable')):
            candidates.add(Path(row['executable']).resolve())
    if len(candidates) != 1:
        raise LabError('FAIL_GROUP_TEST_BINARY')
    binary = candidates.pop()
    if not binary.is_file() or not os.access(binary, os.X_OK):
        raise LabError('FAIL_GROUP_TEST_BINARY')
    return binary


def allocate_ports():
    sockets = []
    try:
        used = []
        for kind in (socket.SOCK_STREAM, socket.SOCK_STREAM, socket.SOCK_DGRAM):
            for _ in range(10):
                s = socket.socket(socket.AF_INET, kind)
                sockets.append(s)
                s.bind((SFU_ADDR, 0))
                port = s.getsockname()[1]
                if port not in used:
                    used.append(port)
                    break
            else:
                raise LabError('FAIL_GROUP_EPHEMERAL_PORTS')
        return sfu.Ports(*used)
    finally:
        for s in sockets:
            s.close()


def http_status(port, path, token=None):
    c = http.client.HTTPConnection(SFU_ADDR, port, timeout=2)
    try:
        headers = {} if token is None else {'Authorization': 'Bearer '+token}
        c.request('GET', path, headers=headers)
        return c.getresponse().status
    finally:
        c.close()


def run(archive, cargo_json, host_inode, uid, gid):
    validate_topology(host_inode)
    if uid <= 0 or gid <= 0:
        raise LabError('FAIL_GROUP_NONROOT_CLIENT_IDS')
    binary = parse_binary(cargo_json)
    processes = []
    old_umask = os.umask(0o077)
    original_spawn = lab.spawn
    def interrupted(_sig, _frame):
        raise LabError('FAIL_INTERRUPTED')
    old_signals = {sig: signal.signal(sig, interrupted) for sig in (signal.SIGINT, signal.SIGTERM)}
    # Root supervises only the disposable namespace. Every daemon/test/proxy is exec'd
    # under the ordinary runner UID/GID with no-new-privs and scrubbed environment.
    def unpriv_spawn(all_processes, argv, env, cwd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, namespace=None):
        os.chown(cwd, uid, gid)
        # Only known test fixture files created by the coordinator in this private directory.
        for name in ('private.pa', 'client.conf'):
            file = cwd/name
            if file.is_file():
                os.chown(file, uid, gid)
        prefix = [] if namespace is None else ['ip', 'netns', 'exec', 'rh-'+namespace]
        prefix += ['setpriv', f'--reuid={uid}', f'--regid={gid}', '--clear-groups', '--no-new-privs', '--']
        return original_spawn(all_processes, [*prefix, *argv], env, cwd, stdin, stdout, stderr)
    lab.spawn = unpriv_spawn
    try:
        with tempfile.TemporaryDirectory(prefix='rh-group-', dir='/tmp') as tmp:
            root = Path(tmp)
            os.chown(root, uid, gid)
            try:
                ports = allocate_ports()
                creds = sfu.mint_credentials()
                ident = {'a': creds.identity_a, 'b': creds.identity_b, 'c': 'lab-c-'+secrets.token_hex(12)}
                server = sfu.extract_verified_server(archive, root/'livekit-server')
                keys, config = root/'keys.json', root/'config.json'
                sfu.write_private_json(keys, {creds.key: creds.secret})
                cfg = sfu.build_config(ports, 'testnet')
                cfg['bind_addresses'] = [SFU_ADDR]
                cfg['rtc']['interfaces'] = {'includes': [BRIDGE]}
                cfg['rtc']['ips'] = {'includes': [SFU_ADDR+'/32']}
                sfu.write_private_json(config, cfg)
                for file in (server, keys, config):
                    os.chown(file, uid, gid)
                server_cmd = [str(server), '--config', str(config), '--key-file', str(keys), '--bind', SFU_ADDR,
                              '--node-ip', SFU_ADDR, '--port', str(ports.signal), '--udp-port', str(ports.rtc_udp),
                              '--rtc.tcp_port', str(ports.rtc_tcp)]
                sp = unpriv_spawn(processes, server_cmd, sfu.build_env(root), root)
                deadline = time.monotonic()+25
                while time.monotonic() < deadline:
                    if sp.poll() is not None:
                        raise LabError('FAIL_GROUP_SFU_STARTUP')
                    try:
                        if http_status(ports.signal, '/') == 200:
                            break
                    except (OSError, http.client.HTTPException):
                        pass
                    time.sleep(0.2)
                else:
                    raise LabError('FAIL_GROUP_SFU_READY')
                print('GROUP_PRIVATE_SFU_READY', flush=True)
                envs = {role: lab.start_pulse(root, role, processes) for role in ROLES}
                lab.tone(root, 'a', envs['a'], processes, 400)
                lab.tone(root, 'b', envs['b'], processes, 700)
                markers = root/'markers'
                markers.mkdir(mode=0o700)
                os.chown(markers, uid, gid)
                tokens = {r: mix_token(creds if r != 'c' else dataclasses.replace(creds, identity_b=ident['c']), ident[r], r == 'a') for r in ROLES}
                bad = dataclasses.replace(creds, secret=secrets.token_urlsafe(36))
                if (any(http_status(ports.signal, '/rtc/validate', token) != 200 for token in tokens.values())
                        or http_status(ports.signal, '/rtc/validate', lab.mint_token(bad, ident['a'])) not in (401,403)):
                    raise LabError('FAIL_GROUP_AUTH_SCOPE')
                children = []
                proxies = []
                for role in ROLES:
                    cwd = root/role
                    # The app's production security policy permits cleartext only to loopback.
                    # Proxy relays signaling from the peer's own loopback through its veth;
                    # ICE/WebRTC media travels directly to the bridge IP, not this TCP proxy.
                    proxy = unpriv_spawn(processes, ['socat', f'TCP4-LISTEN:{ports.signal},bind=127.0.0.1,reuseaddr,fork',
                                                      f'TCP4:{SFU_ADDR}:{ports.signal}'], envs[role], cwd, namespace=role)
                    proxies.append(proxy)
                    time.sleep(0.2)
                    if proxy.poll() is not None:
                        raise LabError('FAIL_GROUP_SIGNAL_PROXY')
                    env = envs[role] | {'RH_LAB_ROLE': role, 'RH_LAB_URL': f'ws://127.0.0.1:{ports.signal}',
                                        'RH_LAB_TOKEN': tokens[role], 'RH_LAB_OTHER': ','.join(ident[r] for r in ROLES if r != role),
                                        'RH_LAB_PUBLISHER': ident['a'], 'RH_LAB_MARKERS': str(markers)}
                    log_path = cwd/'peer-log'
                    with log_path.open('wb') as log:
                        child = unpriv_spawn(processes, [str(binary), 'production_participant_mix_peer', '--exact', '--ignored', '--test-threads=1', '--nocapture'],
                                             env, cwd, stdout=log, stderr=subprocess.STDOUT, namespace=role)
                    child.rh_private_log = log_path
                    children.append(child)
                active = [sp, *children, *proxies]
                if len({c.pid for c in children}) != 3:
                    raise LabError('FAIL_GROUP_DISTINCT_PROCESSES')
                lab.wait_markers(markers, [r+'-joined' for r in ROLES], active, 'GROUP_JOIN')
                lab.mark(markers, 'start-group')
                lab.wait_markers(markers, [r+'-ready' for r in ROLES], active, 'GROUP_PUBLISH')
                lab.wait_markers(markers,['a-stream-ready','b-listening','c-listening'],active,'MIX_STREAM_READY')
                # Allow platform ADM AEC/AGC to stabilize before measuring gain.
                # Reject an unstable baseline instead of comparing a ramp-up cell to an unrelated change.
                time.sleep(8)
                prior=lab.capture(root,envs,processes)
                for attempt in range(4):
                    base=lab.capture(root,envs,processes)
                    ratios=[amplitude(base[role],freq)/max(1,amplitude(prior[role],freq)) for role,freq in [('a',700),('b',400),('b',1000),('c',400),('c',700),('c',1000)]]
                    if all(.72<=x<=1.38 for x in ratios):break
                    prior=base;time.sleep(2)
                else:raise LabError('FAIL_MIX_UNSTABLE_BASELINE')
                for role,freqs in {'a':[700],'b':[400,1000],'c':[400,700,1000]}.items():
                    for freq in freqs:
                        if amplitude(base[role],freq)<45: raise LabError('FAIL_MIX_BASELINE_REAL_SPECTRUM')
                print('MIX_BASELINE_DISTINCT_MIC_STREAM_AND_SECOND_LISTENER',flush=True)
                def phase(name,b_voice,b_stream,check_sender=True):
                    lab.mark(markers,name)
                    try:
                        lab.wait_markers(markers,['b-'+name,'c-'+name],active,'MIX_'+name)
                    except LabError:
                        if name.startswith('receiver-'):
                            # Never emit peer logs or paths. Exact known test diagnostics only.
                            hints=((b'there is no reactor running','RUNTIME_CONTEXT'),(b'no Tokio runtime','RUNTIME_CONTEXT'),
                                   (b'independent native safety receipt deadline','STOP_RECEIPT_TIMEOUT'),(b'independent native safety receipt channel','STOP_RECEIPT_DISCONNECTED'),
                                   (b'actual local mute/unsubscribe','LOCAL_STOP_POSTCONDITION'),(b'receiver selection must be cleared','SELECTION_NOT_CLEARED'),
                                   (b'stale queued activation must reject','STALE_ACTIVATION'),
                                   (b'new explicit consent','FRESH_CONSENT'),(b'new selected stream','FRESH_SELECTION'),
                                   (b'old cleanup must not mute newer selection','STALE_STOP_REPLAY'))
                            for peer in children:
                                if peer.poll() is not None:
                                    with peer.rh_private_log.open('rb') as raw:data=raw.read(262144)
                                    for hint,label in hints:
                                        if hint in data:print('MIX_RECEIVER_FIXED_DIAG_'+label,flush=True)
                        raise
                    time.sleep(1.7);pcm=lab.capture(root,envs,processes)
                    relation(pcm['b'],base['b'],400,b_voice,'B_VOICE_'+name)
                    relation(pcm['b'],base['b'],1000,b_stream,'B_STREAM_'+name)
                    relation(pcm['c'],base['c'],400,100,'C_VOICE_'+name)
                    relation(pcm['c'],base['c'],1000,100,'C_STREAM_'+name)
                    if check_sender:
                        # B's own mic still arrives independently at A and C; compare
                        # their simultaneous normalized same-source ratios, not absolute
                        # AGC amplitude of a third track against a warm-up cell.
                        a_amp=amplitude(pcm['a'],700);c_amp=amplitude(pcm['c'],700)
                        a_ratio=a_amp/max(1,amplitude(base['a'],700));c_ratio=c_amp/max(1,amplitude(base['c'],700))
                        print(f'MIX_UNRELATED_MIC {name} A={a_amp:.1f} C={c_amp:.1f} normalized_A={a_ratio:.2f} normalized_C={c_ratio:.2f}',flush=True)
                        if min(a_amp,c_amp)<45 or min(a_ratio,c_ratio)<.5 or not .55<=a_ratio/max(c_ratio,.01)<=1.8:raise LabError('FAIL_MIX_UNRELATED_MIC_'+name)
                    elif check_sender is None:
                        # Output deafen also stops the sender's mic and explicitly
                        # resuming the output never restores that mic by itself.
                        for target in ('a','c'):
                            relation(pcm[target],base[target],700,0,'B_MIC_MUST_REMAIN_OFF_'+target+'_'+name)
                    print('MIX_PHASE_VERIFIED '+name,flush=True)
                phase('voice-gain',40,100)
                phase('both-gain',40,35)
                phase('receiver-cancel',40,0)
                phase('receiver-reselect',40,35)
                print('MIX_RECEIVER_CANCEL_STALE_ENABLE_REJECTED_OTHER_SOURCES_UNCHANGED',flush=True)
                phase('priority-deafen',0,0,None)
                phase('priority-resume',40,35,None)
                phase('priority-explicit-mic',40,35,True)
                print('MIX_PRIORITY_OUTPUT_BOTH_SILENT_OTHER_LISTENER_UNCHANGED_RESUME_NO_MIC_PASS',flush=True)
                phase('voice-mute',0,35)
                phase('stream-mute',40,0)
                phase('deafen',0,0,False)
                phase('undeafen',40,0,False)
                phase('restore-stream',40,35,False)
                lab.mark(markers,'stop-stream');lab.wait_markers(markers,['a-stream-stopped','b-stream-stopped','c-stream-stopped'],active,'MIX_STOP')
                time.sleep(1.5);pcm=lab.capture(root,envs,processes)
                for role,g in [('b',40),('c',100)]:
                    relation(pcm[role],base[role],400,g,'REVOKE_MIC_'+role);relation(pcm[role],base[role],1000,0,'REVOKE_STREAM_'+role)
                lab.mark(markers,'republish-stream');lab.wait_markers(markers,['a-stream-republished','b-before-reselect','c-before-reselect'],active,'MIX_REPUBLISH')
                time.sleep(1.5);pcm=lab.capture(root,envs,processes)
                for role in ['b','c']:relation(pcm[role],base[role],1000,0,'NO_AUTORESELECT_'+role)
                lab.mark(markers,'reselect-stream');lab.wait_markers(markers,['b-reselected','c-reselected'],active,'MIX_RESELECT')
                time.sleep(2);pcm=lab.capture(root,envs,processes)
                relation(pcm['b'],base['b'],1000,35,'RESELECT_SAVED_GAIN');relation(pcm['c'],base['c'],1000,100,'RESELECT_OTHER_LISTENER')
                phase('zero-gain',0,0,False)
                lab.mark(markers,'finish-mix')
                if any(c.wait(timeout=20)!=0 for c in children):raise LabError('FAIL_MIX_PEER_TEST')
                from headset_receipts import report_private_children
                report_private_children(children)
                print('MIX_INDEPENDENT_RECEIVE_GAIN_MUTE_DEAFEN_REPUBLISH_PASS',flush=True)
            finally:
                for sig in old_signals:
                    signal.signal(sig, signal.SIG_IGN)
                for proc in reversed(processes):
                    sfu.terminate_group(proc)
        print('MIX_MEDIA_PASS (three private network namespaces, synthetic mic/stream PCM, real SFU receive playout and cleanup)', flush=True)
    finally:
        lab.spawn = original_spawn
        os.umask(old_umask)
        for sig, handler in old_signals.items():
            signal.signal(sig, handler)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--cargo-json', type=Path, required=True)
    parser.add_argument('--host-netns-inode', type=int, required=True)
    parser.add_argument('--uid', type=int, required=True)
    parser.add_argument('--gid', type=int, required=True)
    args = parser.parse_args()
    try:
        run(args.archive, args.cargo_json, args.host_netns_inode, args.uid, args.gid)
    except LabError as e:
        print(str(e), flush=True)
        return 1
    except (OSError, ValueError, subprocess.SubprocessError, http.client.HTTPException):
        print('FAIL_GROUP_PRIVATE_RUNTIME', flush=True)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
