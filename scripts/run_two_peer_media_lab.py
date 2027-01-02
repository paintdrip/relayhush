#!/usr/bin/env python3
"""Private Linux two-process production adapter lab, no physical endpoints or uploads."""
from __future__ import annotations

import argparse
import array
import hashlib
import hmac
import json
import math
import os
import secrets
import selectors
import signal
import subprocess
import tempfile
import time
from pathlib import Path

import run_sfu_loopback_lab as sfu
from run_sfu_loopback_lab import LabError

SAMPLE_RATE = 48_000


def audio_cell_metrics(data: bytes, expected: int, local: int):
    if len(data) < SAMPLE_RATE * 2 or len(data) % 2:
        raise LabError('FAIL_AUDIO_SHORT_CAPTURE')
    samples = array.array('h')
    samples.frombytes(data)
    def amplitude(cell, freq):
        phase = 2 * math.pi * freq / SAMPLE_RATE
        a = sum(v * math.cos(phase*i) for i, v in enumerate(cell))
        b = sum(v * math.sin(phase*i) for i, v in enumerate(cell))
        return math.hypot(a, b) * 2 / len(cell)
    result = []
    for i in range(0, len(samples)-SAMPLE_RATE+1, SAMPLE_RATE):
        cell = samples[i:i+SAMPLE_RATE]
        result.append({'rms': math.sqrt(sum(v*v for v in cell)/len(cell)),
                       'peer':amplitude(cell, expected), 'local':amplitude(cell, local)})
    return result


def silent_cell(row):
    return row['rms'] < 120 and row['peer'] < 70


def verify_audio(data: bytes, expected: int, local: int, muted: bool = False) -> None:
    cells = audio_cell_metrics(data,expected,local)
    if muted:
        if not all(silent_cell(cell) for cell in cells):
            raise LabError('FAIL_AUDIO_MUTE_NEGATIVE_CONTROL')
    elif not all(cell['peer'] > 40 and cell['peer'] > 2 * cell['local'] for cell in cells):
        raise LabError('FAIL_AUDIO_REMOTE_SPECTRUM')


def mint_token(creds, who, screen=False):
    # Dedicated short-lived scoped tokens. B has no screen publication permission.
    old = sfu.mint_token(creds, who)
    header, content, _ = old.split('.')
    payload = json.loads(sfu.decode_segment(content))
    payload['video']['canPublishSources'] = ['microphone', 'screen_share'] if screen else ['microphone']
    payload['exp'] = int(time.time()) + 240
    msg = header + '.' + sfu.encode_segment(json.dumps(payload, separators=(',', ':')).encode())
    sig = hmac.new(creds.secret.encode(), msg.encode('ascii'), hashlib.sha256).digest()
    return msg + '.' + sfu.encode_segment(sig)


def binary_from_cargo(path):
    matches = set()
    for line in path.read_text().splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        package = row.get('package_id', '')
        target = row.get('target', {})
        if (row.get('reason') == 'compiler-artifact' and target.get('name') == 'two_peer_media'
                and 'test' in target.get('kind', []) and row.get('profile', {}).get('test') is True
                and ('relayhush-media@' in package or '/crates/media#' in package)
                and row.get('executable')):
            matches.add(Path(row['executable']).resolve())
    if len(matches) != 1:
        raise LabError('FAIL_EXACT_PEER_TEST_EXECUTABLE')
    peer = matches.pop()
    if not peer.is_file() or not os.access(peer, os.X_OK):
        raise LabError('FAIL_EXACT_PEER_TEST_EXECUTABLE')
    return peer


def spawn(all_processes, argv, env, cwd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL):
    proc = subprocess.Popen(argv, env=env, cwd=cwd, stdin=stdin, stdout=stdout,
                            stderr=stderr, start_new_session=True)
    all_processes.append(proc)
    return proc


def start_pulse(root, role, processes, *, gui_names=False):
    parent = root / role
    parent.mkdir(mode=0o700)
    socket_path = parent / 'pulse.sock'
    env = sfu.build_env(parent) | {'PULSE_RUNTIME_PATH': str(parent), 'PULSE_STATE_PATH': str(parent),
                                  'PULSE_SERVER': 'unix:' + str(socket_path), 'XDG_RUNTIME_DIR': str(parent),
                                  'DBUS_SYSTEM_BUS_ADDRESS': 'unix:path=' + str(parent/'absent-system-bus'),
                                  'DBUS_SESSION_BUS_ADDRESS': 'unix:path=' + str(parent/'absent-session-bus')}
    # No system/user PA modules are loaded. Only private UNIX socket and virtual sinks/sources.
    conf = parent / 'private.pa'
    conf.write_text(
        '.fail\n'
        'load-module module-null-sink sink_name=micfeed rate=48000 channels=1 channel_map=mono\n'
        'load-module module-null-sink sink_name=altfeed rate=48000 channels=1 channel_map=mono\n'
        'load-module module-null-sink sink_name=out rate=48000 channels=1 channel_map=mono sink_properties=device.description=RH_LAB_OUT\n'
        'load-module module-remap-source source_name=mic master=micfeed.monitor source_properties=device.description=RH_LAB_MIC\n'
        'load-module module-remap-source source_name=alt master=altfeed.monitor source_properties=device.description=RH_LAB_ALT\n'
        'set-default-sink out\nset-default-source mic\n'
        f'load-module module-native-protocol-unix socket={socket_path} auth-anonymous=1\n')
    if gui_names:
        # Only fixed first-party virtual fixture module descriptions change; the actual
        # source/sink IDs, private Unix routing and non-GUI test defaults remain intact.
        conf.write_text(conf.read_text().replace('set-default-sink out\nset-default-source mic\n','set-default-sink altfeed\nset-default-source alt\n').replace('device.description=RH_LAB_MIC\n','device.description=Juniper\n').replace('device.description=RH_LAB_OUT\n','device.description=Cobalt\n'))
    client_conf = parent / 'client.conf'
    client_conf.write_text('autospawn = no\n')
    env['PULSE_CLIENTCONFIG'] = str(client_conf)
    proc = spawn(processes, ['pulseaudio', '-n', '-F', str(conf), '--daemonize=no', '--use-pid-file=no',
                             '--exit-idle-time=-1', '--disable-shm=yes', '--log-target=stderr'], env, parent)
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        if proc.poll() is not None:
            raise LabError('FAIL_VIRTUAL_PULSE_STARTUP')
        result = subprocess.run(['pactl', 'list', 'short', 'sinks'], env=env, cwd=parent,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=2)
        if result.returncode == 0:
            sinks = {line.split()[1] for line in result.stdout.splitlines() if len(line.split()) >= 2}
            if sinks != {b'micfeed', b'altfeed', b'out'}:
                raise LabError('FAIL_UNEXPECTED_VIRTUAL_SINKS')
            result = subprocess.run(['pactl', 'list', 'short', 'sources'], env=env, cwd=parent,
                                    stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=2, check=True)
            sources = {line.split()[1] for line in result.stdout.splitlines() if len(line.split()) >= 2}
            if sources != {b'micfeed.monitor', b'altfeed.monitor', b'out.monitor', b'mic', b'alt'}:
                raise LabError('FAIL_UNEXPECTED_VIRTUAL_SOURCES')
            return env
        time.sleep(0.1)
    raise LabError('FAIL_VIRTUAL_PULSE_READY')


def tone(root, role, env, processes, freq, seconds=230):
    if type(seconds) is not int or not 1 <= seconds <= 600:
        raise LabError('FAIL_TONE_DURATION')
    parent = root / role
    path = parent / 'tone.raw'
    # Generated synthetic stimulus only, amplitude modulation avoids purely static source.
    cell = array.array('h', (int(8000 * (0.75 + 0.25 * math.sin(2*math.pi*5*i/SAMPLE_RATE))
                                 * math.sin(2*math.pi*freq*i/SAMPLE_RATE)) for i in range(SAMPLE_RATE)))
    with path.open('wb') as out:
        for _ in range(seconds):
            out.write(cell.tobytes())
    with path.open('rb') as inp:
        return spawn(processes, ['pacat', '--playback', '--raw', '--rate=48000', '--channels=1',
                                 '--format=s16le', '--device=micfeed', '--latency-msec=100'], env, parent, stdin=inp)


def capture(root, envs, processes, seconds=2, *, include_fixture_inputs=False, witness_named_mics=False, delivery_clock=None):
    readers = {}
    count = SAMPLE_RATE * 2 * seconds
    with selectors.DefaultSelector() as selector:
        for role, env in envs.items():
            sources=[(role,'out.monitor')]
            if include_fixture_inputs:
                # The only additional recorder is the monitor of the generated
                # test-tone null sink in this role's own private Pulse server.
                socket_path=root/role/'pulse.sock'
                if (role not in ('a','b','c') or socket_path.resolve()!=socket_path
                        or not socket_path.is_socket() or env.get('PULSE_SERVER')!='unix:'+str(socket_path)):
                    raise LabError('FAIL_MIX_SYNTHETIC_INPUT_SCOPE')
                sources.append((role+'_input','micfeed.monitor'))
                # On a *failed* isolated lab only: inspect the explicitly provisioned
                # remap of the generated null sink, never any default/system device.
                if witness_named_mics and role in ('a','b'):
                    modules=subprocess.run(['/usr/bin/pactl','-f','json','list','modules'],env=env,
                                           check=True,capture_output=True,timeout=2)
                    wires=[m for m in json.loads(modules.stdout) if m.get('name')=='module-remap-source'
                           and {'source_name=mic','master=micfeed.monitor'}<=set(m.get('argument','').split())]
                    if len(wires)!=1:raise LabError('FAIL_MIX_NAMED_SYNTHETIC_REMAP_SCOPE')
                    sources.append((role+'_remap','mic'))
            for identifier,device in sources:
                proc = spawn(processes, ['pacat', '--record', '--raw', '--rate=48000', '--channels=1',
                                         '--format=s16le', '--device='+device, '--latency-msec=100'],
                             env, root / role, stdout=subprocess.PIPE)
                if delivery_clock is not None:delivery_clock.started(identifier,time.monotonic())
                readers[identifier] = (proc, bytearray())
                selector.register(proc.stdout, selectors.EVENT_READ, identifier)
        try:
            deadline = time.monotonic() + seconds + 5
            while selector.get_map():
                if time.monotonic() > deadline:
                    raise LabError('FAIL_VIRTUAL_PLAYOUT_CAPTURE_TIMEOUT')
                for key, _ in selector.select(0.25):
                    proc, captured = readers[key.data]
                    chunk = os.read(key.fd, min(8192, count-len(captured)))
                    if not chunk:
                        raise LabError('FAIL_VIRTUAL_PLAYOUT_CAPTURE_EOF')
                    captured.extend(chunk)
                    if delivery_clock is not None:delivery_clock.read(key.data,len(captured),time.monotonic())
                    if len(captured) == count:
                        selector.unregister(key.fileobj)
            return {role: bytes(data) for role, (_, data) in readers.items()}
        finally:
            for proc, _ in readers.values():
                sfu.terminate_group(proc)
                processes.remove(proc)
                proc.stdout.close()


def mark(dir, name):
    (dir / name).write_bytes(b'ok')


# Only these exact fixture-owned marker names are inspected, never their
# contents, raw peer logs, paths, HWNDs, track IDs or real identities. Order
# describes the last completed explicit screen checkpoint for each role.
SCREEN_CHECKPOINTS = {
    'a': (('a-diag-screen-enter','ENTERED'),('a-screen-started','PUBLISHED'),
          ('a-diag-moving-confirmed','MOVING_CONFIRMED'),('a-diag-red-accepted','RED_ACCEPTED'),
          ('a-diag-final-accepted','FINAL_ACCEPTED'),('a-diag-consumer-verified','CONSUMER_VERIFIED'),
          ('a-diag-health-verified','HEALTH_VERIFIED'),('a-screen-stopped','STOPPED')),
    'b': (('b-diag-screen-enter','ENTERED'),('b-diag-advertised','ADVERTISED'),
          ('b-diag-invalid-refused','INVALID_REFUSED'),('b-diag-initial-selected','INITIAL_SELECTED'),
          ('b-diag-initial-colors','INITIAL_COLORS'),('b-diag-new-permit','NEW_PERMIT'),
          ('b-diag-old-revoked','OLD_REVOKED'),('b-diag-old-dropped','OLD_DROPPED'),
          ('b-diag-replacement-selected','REPLACEMENT_SELECTED'),('b-diag-stale-cleaned','STALE_CLEANED'),
          ('b-diag-replacement-frame','REPLACEMENT_FRAME'),('b-moving-verified','MOVING_VERIFIED'),
          ('b-final-green-decoded','FINAL_GREEN_DECODED'),('b-diag-stop-issued','STOP_ISSUED'),
          ('b-diag-stop-revoked','STOP_REVOKED'),('b-screen-verified','VERIFIED'),
          ('b-screen-unpublished','UNPUBLISHED')),
}


def report_screen_diagnostic(dir,children):
    # Tags are assigned only by our synthetic peer launcher. Duplicates or
    # unrecognized roles do not become diagnostic identities.
    for role, checkpoints in SCREEN_CHECKPOINTS.items():
        matching=[child for child in children[:12] if getattr(child,'rh_lab_role',None)==role]
        if len(matching)!=1:continue
        latest='NOT_ENTERED'
        for leaf,label in checkpoints:
            path=dir/leaf
            if path.is_file() and not path.is_symlink():latest=label
        result=matching[0].poll()
        process='RUNNING' if result is None else 'EXIT_ZERO' if result==0 else 'SIGNAL' if result<0 else 'EXIT_NONZERO'
        print('TWO_PEER_SCREEN_DIAGNOSTIC role='+role.upper()+' stage='+latest+' process='+process,flush=True)


def wait_markers(dir, names, children, stage):
    from headset_receipts import report_private_children
    deadline = time.monotonic() + 40
    while time.monotonic() < deadline:
        if all((dir / n).is_file() for n in names):
            return
        for child in children:
            if child.poll() is not None:
                if stage=='SCREEN':report_screen_diagnostic(dir,children)
                report_private_children(children)
                if hasattr(child, 'rh_private_log'):
                    with child.rh_private_log.open('rb') as log:
                        data = log.read(262144)
                    for hint, label in ((b'production session connect', 'CONNECT'), (b'explicit virtual input', 'INPUT_ENUM'),
                                        (b'explicit alternate virtual input', 'ALT_INPUT_ENUM'), (b'explicit virtual output', 'OUTPUT_ENUM'),
                                        (b'select virtual mic', 'INPUT_SELECT'), (b'select virtual output', 'OUTPUT_SELECT'),
                                        (b'publish virtual mic', 'MIC_PUBLISH'), (b'production mute', 'MIC_MUTE'),
                                        (b'publish production screen', 'SCREEN_PUBLISH'), (b'explicit production screen selection', 'SCREEN_SELECT'),
                                        (b'both changing decoded remote colors', 'SCREEN_DECODE'), (b'old view revoked', 'SCREEN_OLD_REVOKED'),
                                        (b'new explicit selection survives stale receiver drop', 'SCREEN_REPLACEMENT_SELECT'),
                                        (b'delayed cleanup of old view', 'SCREEN_STALE_CLEANUP'),
                                        (b'delayed cleanup cannot cancel the replacement view', 'SCREEN_REPLACEMENT_FRAME'),
                                        (b'last red baseline accepted', 'SCREEN_LAST_RED'), (b'final capture did not survive native backpressure', 'SCREEN_FINAL_BACKPRESSURE'),
                                        (b'single final green repaint was not decoded remotely', 'SCREEN_FINAL_REPAINT'),
                                        (b'cancel viewing', 'SCREEN_CANCEL'), (b'revoked receiver', 'SCREEN_REVOKED_RECEIVER'), (b'remote publication removed', 'SCREEN_UNPUBLISH'), (b'production rejoin', 'REJOIN')):
                        if hint in data:
                            raise LabError('FAIL_PEER_' + label)
                raise LabError('FAIL_PEER_EXIT_' + stage)
        time.sleep(0.05)
    if stage=='SCREEN':report_screen_diagnostic(dir,children)
    report_private_children(children)
    raise LabError('FAIL_PHASE_TIMEOUT_' + stage)


def run(archive, cargo_json, host_inode):
    sfu.require_isolation(host_inode, 'testnet')
    peer = binary_from_cargo(cargo_json)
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
                server_proc = spawn(processes, sfu.server_command(server, config, keys, ports, 'testnet'),
                                    sfu.build_env(root), root)
                sfu.wait_ready(server_proc, ports.signal)
                print('TWO_PEER_SFU_READY', flush=True)
                envs = {role: start_pulse(root, role, processes) for role in ('a', 'b')}
                tone(root, 'a', envs['a'], processes, 400)
                tone(root, 'b', envs['b'], processes, 700)
                print('TWO_PEER_PRIVATE_VIRTUAL_ENDPOINTS_READY', flush=True)
                tokens = {'a': mint_token(creds, creds.identity_a, True), 'b': mint_token(creds, creds.identity_b)}
                invalid = sfu.Credentials(creds.key, secrets.token_urlsafe(36), creds.room, creds.identity_a, creds.identity_b)
                sfu.verify_authorization(ports.signal, tokens['a'], tokens['b'], mint_token(invalid, creds.identity_a))
                markers = root / 'markers'
                markers.mkdir(mode=0o700)
                children = []
                for role, other in [('a', creds.identity_b), ('b', creds.identity_a)]:
                    env = envs[role] | {'RH_LAB_URL': f'ws://127.0.0.1:{ports.signal}', 'RH_LAB_ROLE': role,
                                         'RH_LAB_OTHER': other, 'RH_LAB_TOKEN': tokens[role],
                                         'RH_LAB_MARKERS': str(markers)}
                    private_log = root/role/'peer-log'
                    with private_log.open('wb') as log:
                        child = spawn(processes, [str(peer), 'production_session_peer', '--exact', '--ignored', '--test-threads=1'],
                                      env, root/role, stdout=log, stderr=subprocess.STDOUT)
                    child.rh_private_log = private_log
                    child.rh_lab_role = role
                    children.append(child)
                active = [server_proc, *children]
                assert children[0].pid != children[1].pid
                wait_markers(markers, ['a-joined', 'b-joined'], active, 'JOIN')
                quiet = capture(root, envs, processes)
                verify_audio(quiet['a'], 700, 400, True)
                verify_audio(quiet['b'], 400, 700, True)
                mark(markers, 'start-voice')
                wait_markers(markers, ['a-talking', 'b-talking'], active, 'PUBLISH')
                time.sleep(3)
                pcm = capture(root, envs, processes)
                verify_audio(pcm['a'], 700, 400)
                verify_audio(pcm['b'], 400, 700)
                mark(markers, 'voice-verified')
                print('TWO_PEER_DUPLEX_VIRTUAL_VOICE_VERIFIED', flush=True)
                wait_markers(markers, ['a-muted'], active, 'MUTE')
                time.sleep(3)
                pcm = capture(root, envs, processes)
                verify_audio(pcm['a'], 700, 400)
                verify_audio(pcm['b'], 400, 700, True)
                mark(markers, 'mute-verified')
                print('TWO_PEER_MUTE_VERIFIED', flush=True)
                wait_markers(markers, ['a-selector-verified', 'a-reactivated'], active, 'SELECTOR')
                time.sleep(3)
                pcm = capture(root, envs, processes)
                verify_audio(pcm['a'], 700, 400)
                verify_audio(pcm['b'], 400, 700)
                mark(markers, 'reactivation-verified')
                print('TWO_PEER_SELECTOR_REACTIVATION_VERIFIED', flush=True)
                wait_markers(markers, ['a-screen-started', 'b-screen-verified', 'b-final-green-decoded', 'a-screen-stopped', 'b-screen-unpublished'], active, 'SCREEN')
                print('TWO_PEER_FINAL_SINGLE_REPAINT_DECODED_NO_NEW_CAPTURE_CALLBACK', flush=True)
                print('TWO_PEER_CHANGING_ENCODED_SCREEN_AND_STOP_VERIFIED', flush=True)
                wait_markers(markers, ['a-left', 'b-left'], active, 'LEAVE')
                mark(markers, 'rejoin')
                wait_markers(markers, ['a-rejoined', 'b-rejoined'], active, 'REJOIN')
                mark(markers, 'finish')
                if any(child.wait(timeout=20) != 0 for child in children):
                    raise LabError('FAIL_PEER_TEST_RESULT')
                if server_proc.poll() is not None:
                    raise LabError('FAIL_SFU_EXIT')
                print('TWO_PEER_CLEAN_REJOIN_VERIFIED', flush=True)
            finally:
                for sig in previous_signals:
                    signal.signal(sig, signal.SIG_IGN)
                for process in reversed(processes):
                    sfu.terminate_group(process)
        print('TWO_PEER_MEDIA_PASS (isolated same-host, two processes; virtual audio and synthetic screen; teardown complete)', flush=True)
    finally:
        for sig, handler in previous_signals.items():
            signal.signal(sig, handler)
        os.umask(old)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--archive', type=Path, required=True)
    parser.add_argument('--cargo-json', type=Path, required=True)
    parser.add_argument('--host-netns-inode', type=int, required=True)
    args = parser.parse_args()
    try:
        run(args.archive, args.cargo_json, args.host_netns_inode)
    except LabError as err:
        print(str(err), flush=True)
        return 1
    except (OSError, ValueError, subprocess.SubprocessError):
        print('FAIL_PRIVATE_LAB_RUNTIME', flush=True)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
