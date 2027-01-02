#!/usr/bin/env python3
"""Real control-server-authorized media lab. No generated positive JWTs or host networking."""
from __future__ import annotations

import argparse
import hashlib
import hmac
import http.client
import json
import os
import signal
import socket
import subprocess
import tempfile
import time
from pathlib import Path

import run_sfu_loopback_lab as sfu
import run_two_peer_media_lab as lab
from run_sfu_loopback_lab import LabError


def control_binary_from_cargo(path):
    matches = set()
    for line in path.read_text().splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        target = row.get('target', {})
        package = row.get('package_id', '')
        if (row.get('reason') == 'compiler-artifact'
                and target.get('name') == 'relayhush-server'
                and 'bin' in target.get('kind', [])
                and ('relayhush-server@' in package or '/crates/server#' in package)
                and row.get('executable') and not row.get('profile', {}).get('test')):
            matches.add(Path(row['executable']).resolve())
    if len(matches) != 1:
        raise LabError('FAIL_EXACT_CONTROL_EXECUTABLE')
    binary = matches.pop()
    if not binary.is_file() or not os.access(binary, os.X_OK):
        raise LabError('FAIL_EXACT_CONTROL_EXECUTABLE')
    return binary


def control_request(port, method, path, body=None, bearer=None, expected=200):
    # Fixed loopback endpoint, bounded response, no redirects/proxies/body logs.
    connection = http.client.HTTPConnection('127.0.0.1', port, timeout=3.0)
    headers = {'Content-Type': 'application/json'}
    if bearer is not None:
        headers['Authorization'] = 'Bearer ' + bearer
    try:
        connection.request(method, path, json.dumps(body) if body is not None else None, headers)
        response = connection.getresponse()
        if response.status != expected:
            raise LabError('FAIL_CONTROL_HTTP_STATUS_' + str(response.status) + '_EXPECTED_' + str(expected))
        data = response.read(65537)
        if len(data) > 65536:
            raise LabError('FAIL_CONTROL_RESPONSE_TOO_LARGE')
        value = json.loads(data)
        if expected != 200 and (not isinstance(value, dict) or set(value) != {'error'}):
            raise LabError('FAIL_CONTROL_DENIAL_CONTAINS_UNEXPECTED_DATA')
        return value
    except (OSError, http.client.HTTPException, ValueError):
        raise LabError('FAIL_CONTROL_HTTP_TRANSPORT_OR_JSON') from None
    finally:
        connection.close()


def start_control(root, binary, ports, creds, processes):
    # Namespace is verified before calling. The production binary itself rejects
    # non-loopback HTTP binds; the database and settings are temporary/private.
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    url = f'ws://127.0.0.1:{port}'
    control_root = root / 'control'
    control_root.mkdir(mode=0o700)
    env = sfu.build_env(control_root) | {
        'RELAYHUSH_BIND': f'127.0.0.1:{port}',
        'RELAYHUSH_DB': str(control_root / 'control.sqlite'),
        'RELAYHUSH_LIVEKIT_URL': url,
        'RELAYHUSH_LIVEKIT_UPSTREAM':f'ws://127.0.0.1:{ports.signal}',
        'RELAYHUSH_LIVEKIT_KEY': creds.key,
        'RELAYHUSH_LIVEKIT_SECRET': creds.secret,
    }
    proc = lab.spawn(processes, [str(binary)], env, control_root)
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise LabError('FAIL_CONTROL_STARTUP')
        try:
            if control_request(port, 'GET', '/health') == {'status': 'ok'}:
                return proc, port, url
        except LabError:
            pass
        time.sleep(0.1)
    raise LabError('FAIL_CONTROL_READY_TIMEOUT')


def positive_id(value):
    if type(value) is not int or value <= 0:
        raise LabError('FAIL_CONTROL_ID')
    return value


def private_token(value):
    if not isinstance(value, str) or len(value) != 43:
        raise LabError('FAIL_CONTROL_BEARER_OR_LEASE_FORMAT')
    return value


def verify_grant(result, expected_url, key, secret, identity, channel, now):
    """Validate (but do not generate or alter) a production-issued positive JWT."""
    if not isinstance(result, dict) or set(result) != {'url', 'token'} or result['url'] != expected_url:
        raise LabError('FAIL_CONTROL_SFU_URL')
    try:
        token = result['token']
        header, payload, signature = token.split('.')
        want_signature = hmac.new(secret.encode(), (header + '.' + payload).encode('ascii'),
                                  hashlib.sha256).digest()
        if not hmac.compare_digest(want_signature, sfu.decode_segment(signature)):
            raise LabError('FAIL_CONTROL_SFU_SIGNATURE')
        if json.loads(sfu.decode_segment(header)) != {'alg': 'HS256', 'typ': 'JWT'}:
            raise LabError('FAIL_CONTROL_SFU_HEADER')
        claims = json.loads(sfu.decode_segment(payload))
        if set(claims) != {'iss', 'sub', 'nbf', 'exp', 'video'}:
            raise LabError('FAIL_CONTROL_SFU_EXTRA_CLAIMS')
        if claims['iss'] != key or claims['sub'] != identity:
            raise LabError('FAIL_CONTROL_SFU_IDENTITY')
        if not (now - 15 <= claims['nbf'] <= now
                and now + 105 <= claims['exp'] <= now + 125):
            raise LabError('FAIL_CONTROL_SFU_EXPIRY')
        expected_grant = {
            'roomJoin': True, 'room': f'space-{channel}', 'canPublish': True,
            'canSubscribe': True, 'canPublishData': False,
            'canUpdateOwnMetadata':False,
            'canPublishSources': ['microphone', 'screen_share', 'screen_share_audio'],
        }
        if claims['video'] != expected_grant:
            raise LabError('FAIL_CONTROL_SFU_SCOPE')
        return token
    except (AttributeError, TypeError, KeyError, ValueError, UnicodeError):
        raise LabError('FAIL_CONTROL_SFU_MALFORMED') from None


def tamper_signature(token):
    # Invalid signature negative control only. Neither accepted/media JWT is
    # generated or rewritten by Python.
    prefix, signature = token.rsplit('.', 1)
    return prefix + '.' + ('A' if signature[0] != 'A' else 'B') + signature[1:]


def register_and_authorize(port, url, key, secret):
    def post(path, bearer, body, expected=200):
        return control_request(port, 'POST', path, body, bearer, expected)
    users = {}
    bearers = {}
    for role in ('a', 'b', 'outsider'):
        new = post('/api/register', None, {'name': f'Authorized test {role}'})
        users[role] = positive_id(new['user_id'])
        bearers[role] = private_token(new['token'])
        me = control_request(port, 'GET', '/api/me', bearer=bearers[role])
        if me['user_id'] != users[role]:
            raise LabError('FAIL_CONTROL_IDENTITY_BINDING')
    if len(set(users.values())) != 3 or len(set(bearers.values())) != 3:
        raise LabError('FAIL_CONTROL_DISTINCT_IDENTITIES')
    parent = positive_id(post('/api/spaces', bearers['a'], {'name': 'Authorized media lab'})['id'])
    space = f'/api/spaces/{parent}'
    invite = post(space + '/invite', bearers['a'], {})['code']
    joined = post('/api/join', bearers['b'], {'code': invite})
    if joined['id'] != parent:
        raise LabError('FAIL_CONTROL_MEMBERSHIP')
    # One-use invite and outsider cannot call even with a borrowed valid lease.
    post('/api/join', bearers['outsider'], {'code': invite}, expected=409)
    channel = post(space + '/channels', bearers['a'], {'name': 'Voice test', 'kind': 'voice'})
    if channel['kind'] != 'voice':
        raise LabError('FAIL_CONTROL_CHANNEL_KIND')
    child = positive_id(channel['id'])
    if child == parent:
        raise LabError('FAIL_CONTROL_CHANNEL_ID')
    call = f'/api/spaces/{child}/call'
    channels = control_request(port, 'GET', space + '/channels', bearer=bearers['b'])
    if not any(row['id'] == child and row['kind'] == 'voice' for row in channels):
        raise LabError('FAIL_CONTROL_CHANNEL_INHERITANCE')
    post(call + '/token', bearers['b'], {'lease': 'x', 'mode': 'sfu'}, expected=403)
    post(call + '/join', bearers['outsider'], {}, expected=403)
    leases = {role: private_token(post(call + '/join', bearers[role], {})['lease'])
              for role in ('a', 'b')}
    if leases['a'] == leases['b']:
        raise LabError('FAIL_CONTROL_DISTINCT_LEASES')
    post(call + '/token', bearers['outsider'], {'lease': leases['a'], 'mode': 'sfu'}, expected=403)
    post(call + '/token', bearers['b'], {'lease': leases['a'], 'mode': 'sfu'}, expected=409)
    post(call + '/token', None, {'lease': leases['a'], 'mode': 'sfu'}, expected=401)
    identities = {role: f'user-{users[role]}.'+hashlib.sha256(leases[role].encode()).hexdigest()[:32] for role in ('a', 'b')}
    tokens = {}
    urls = {}
    for role in ('a', 'b'):
        result = post(call + '/token', bearers[role], {'lease': leases[role], 'mode': 'sfu'})
        tokens[role] = verify_grant(result, url, key, secret, identities[role], child, int(time.time()))
        urls[role] = result['url']
    if tokens['a'] == tokens['b']:
        raise LabError('FAIL_CONTROL_DISTINCT_SFU_TOKENS')
    active_users = {users['a'], users['b']}
    return tokens, urls, identities, (port, call, bearers, leases, active_users)


def renew_control(control):
    port, call, bearers, leases, active_users = control
    for role in ('a', 'b'):
        status = control_request(port, 'POST', call + '/heartbeat', {'lease': leases[role]}, bearers[role])
        if status['lease'] != leases[role] or status['route'] != 'sfu':
            raise LabError('FAIL_CONTROL_HEARTBEAT_ROUTE')
        if {m['user_id'] for m in status['members']} != active_users:
            raise LabError('FAIL_CONTROL_MEMBERSHIP_CHANGED')


def leave_control(control):
    port, call, bearers, leases, _ = control
    for role in ('a', 'b'):
        if control_request(port, 'POST', call + '/leave', {'lease': leases[role]}, bearers[role]) != {'ok': True}:
            raise LabError('FAIL_CONTROL_LEAVE')
        control_request(port, 'POST', call + '/token', {'lease': leases[role], 'mode': 'sfu'},
                        bearers[role], expected=403)


def run(archive, cargo_json, control_cargo_json, host_inode):
    sfu.require_isolation(host_inode, 'testnet')
    peer = lab.binary_from_cargo(cargo_json)
    control_binary = control_binary_from_cargo(control_cargo_json)
    processes = []
    old = os.umask(0o077)
    def interrupted(_signum, _frame):
        raise LabError('FAIL_INTERRUPTED')
    previous_signals = {sig: signal.signal(sig, interrupted) for sig in (signal.SIGINT, signal.SIGTERM)}
    try:
        with tempfile.TemporaryDirectory(prefix='rhpm-', dir='/tmp') as tmp:
            root = Path(tmp)
            try:
                ports = sfu.allocate_ports('testnet')
                creds = sfu.mint_credentials()
                server = sfu.extract_verified_server(archive, root/'livekit-server')
                keys, config = root/'keys.json', root/'config.json'
                sfu.write_private_json(keys, {creds.key: creds.secret})
                sfu.write_private_json(config, sfu.build_config(ports, 'testnet'))
                server_proc = lab.spawn(processes, sfu.server_command(server, config, keys, ports, 'testnet'),
                                    sfu.build_env(root), root)
                sfu.wait_ready(server_proc, ports.signal)
                print('TWO_PEER_SFU_READY', flush=True)
                envs = {role: lab.start_pulse(root, role, processes) for role in ('a', 'b')}
                lab.tone(root, 'a', envs['a'], processes, 400)
                lab.tone(root, 'b', envs['b'], processes, 700)
                print('TWO_PEER_PRIVATE_VIRTUAL_ENDPOINTS_READY', flush=True)
                control_proc, control_port, url = start_control(root, control_binary, ports, creds, processes)
                tokens, urls, identities, control = register_and_authorize(control_port, url, creds.key, creds.secret)
                renew_control(control)
                print('AUTHORIZED_CONTROL_REGISTER_INVITE_VOICE_LEASE_AND_OUTSIDER_DENIAL_VERIFIED', flush=True)
                sfu.verify_authorization(control_port, tokens['a'], tokens['b'], tamper_signature(tokens['a']))
                print('AUTHORIZED_CONTROL_TOKEN_SCOPE_AND_LIVEKIT_SIGNATURE_VERIFIED', flush=True)
                markers = root / 'markers'
                markers.mkdir(mode=0o700)
                children = []
                for role, other in [('a', identities['b']), ('b', identities['a'])]:
                    env = envs[role] | {'RH_LAB_URL': urls[role], 'RH_LAB_ROLE': role,
                                         'RH_LAB_OTHER': other, 'RH_LAB_TOKEN': tokens[role],
                                         'RH_LAB_MARKERS': str(markers)}
                    private_log = root/role/'peer-log'
                    with private_log.open('wb') as log:
                        child = lab.spawn(processes, [str(peer), 'production_session_peer', '--exact', '--ignored', '--test-threads=1'],
                                      env, root/role, stdout=log, stderr=subprocess.STDOUT)
                    child.rh_private_log = private_log
                    child.rh_lab_role = role
                    children.append(child)
                active = [server_proc, control_proc, *children]
                assert children[0].pid != children[1].pid
                lab.wait_markers(markers, ['a-joined', 'b-joined'], active, 'JOIN')
                quiet = lab.capture(root, envs, processes)
                lab.verify_audio(quiet['a'], 700, 400, True)
                lab.verify_audio(quiet['b'], 400, 700, True)
                lab.mark(markers, 'start-voice')
                lab.wait_markers(markers, ['a-talking', 'b-talking'], active, 'PUBLISH')
                time.sleep(3)
                pcm = lab.capture(root, envs, processes)
                lab.verify_audio(pcm['a'], 700, 400)
                lab.verify_audio(pcm['b'], 400, 700)
                renew_control(control)
                lab.mark(markers, 'voice-verified')
                print('TWO_PEER_DUPLEX_VIRTUAL_VOICE_VERIFIED', flush=True)
                lab.wait_markers(markers, ['a-muted'], active, 'MUTE')
                time.sleep(3)
                pcm = lab.capture(root, envs, processes)
                lab.verify_audio(pcm['a'], 700, 400)
                lab.verify_audio(pcm['b'], 400, 700, True)
                lab.mark(markers, 'mute-verified')
                print('TWO_PEER_MUTE_VERIFIED', flush=True)
                lab.wait_markers(markers, ['a-selector-verified', 'a-reactivated'], active, 'SELECTOR')
                time.sleep(3)
                pcm = lab.capture(root, envs, processes)
                lab.verify_audio(pcm['a'], 700, 400)
                lab.verify_audio(pcm['b'], 400, 700)
                renew_control(control)
                lab.mark(markers, 'reactivation-verified')
                print('TWO_PEER_SELECTOR_REACTIVATION_VERIFIED', flush=True)
                lab.wait_markers(markers, ['a-screen-started', 'b-screen-verified', 'b-final-green-decoded', 'a-screen-stopped', 'b-screen-unpublished'], active, 'SCREEN')
                print('TWO_PEER_FINAL_SINGLE_REPAINT_DECODED_NO_NEW_CAPTURE_CALLBACK', flush=True)
                print('TWO_PEER_CHANGING_ENCODED_SCREEN_AND_STOP_VERIFIED', flush=True)
                lab.wait_markers(markers, ['a-left', 'b-left'], active, 'LEAVE')
                renew_control(control)
                lab.mark(markers, 'rejoin')
                lab.wait_markers(markers, ['a-rejoined', 'b-rejoined'], active, 'REJOIN')
                lab.mark(markers, 'finish')
                if any(child.wait(timeout=20) != 0 for child in children):
                    raise LabError('FAIL_PEER_TEST_RESULT')
                renew_control(control)
                leave_control(control)
                print('AUTHORIZED_CONTROL_LEAVE_AND_STALE_LEASE_DENIAL_VERIFIED', flush=True)
                if server_proc.poll() is not None or control_proc.poll() is not None:
                    raise LabError('FAIL_SFU_EXIT')
                print('TWO_PEER_CLEAN_REJOIN_VERIFIED', flush=True)
            finally:
                for sig in previous_signals:
                    signal.signal(sig, signal.SIG_IGN)
                for process in reversed(processes):
                    sfu.terminate_group(process)
        print('AUTHORIZED_TWO_PEER_MEDIA_PASS (real control leases/tokens, isolated host, virtual audio/synthetic screen, teardown complete)', flush=True)
    finally:
        for sig, handler in previous_signals.items():
            signal.signal(sig, handler)
        os.umask(old)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--cargo-json', type=Path, required=True)
    parser.add_argument('--control-cargo-json', type=Path, required=True)
    parser.add_argument('--host-netns-inode', type=int, required=True)
    args = parser.parse_args()
    try:
        run(args.archive, args.cargo_json, args.control_cargo_json, args.host_netns_inode)
    except LabError as err:
        print(str(err), flush=True)
        return 1
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError):
        print('FAIL_PRIVATE_LAB_RUNTIME', flush=True)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
