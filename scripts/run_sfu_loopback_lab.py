#!/usr/bin/env python3
"""One isolated, subprocess-only LiveKit loopback lab. No secret output or artifact upload."""
from __future__ import annotations

import argparse
import base64
import hashlib
import hmac
import http.client
import json
import os
from pathlib import Path
import secrets
import shutil
import signal
import socket
import subprocess
import sys
import tarfile
import tempfile
import time
from dataclasses import dataclass

SERVER_VERSION = '1.14.1'
SERVER_URL = 'https://github.com/livekit/livekit/releases/download/v1.14.1/livekit_1.14.1_linux_amd64.tar.gz'
SERVER_SHA256 = '29343c0fec9fd0ef87e68fd339eb7aae4b8c9c22217db7b5695bb0290f91eb54'
TOKEN_TTL_SECONDS = 180
READY_TIMEOUT_SECONDS = 25
CLIENT_TIMEOUT_SECONDS = 90
TEST_NAME = 'actual_duplex_pcm_over_sfu'
TESTNET_IP = '192.0.2.1' # RFC 5737 documentation-only address
TESTNET_DEV = 'rh-lab0'
IP_COMMAND = '/usr/sbin/ip'


class LabError(Exception):
    """Only fixed safe error labels; never forward library exceptions or process output."""


@dataclass(frozen=True, repr=False)
class Credentials:
    key: str
    secret: str
    room: str
    identity_a: str
    identity_b: str


@dataclass(frozen=True)
class Ports:
    signal: int
    rtc_tcp: int
    rtc_udp: int


def mint_credentials() -> Credentials:
    return Credentials('API' + secrets.token_hex(12), secrets.token_urlsafe(36),
                       'relayhush-lab-' + secrets.token_hex(12),
                       'lab-a-' + secrets.token_hex(12), 'lab-b-' + secrets.token_hex(12))


def encode_segment(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')


def decode_segment(segment: str) -> bytes:
    return base64.urlsafe_b64decode(segment + '=' * (-len(segment) % 4))


def mint_token(credentials: Credentials, identity: str, now: int | None = None) -> str:
    if identity not in (credentials.identity_a, credentials.identity_b):
        raise LabError('FAIL_INVALID_LAB_IDENTITY')
    now = int(time.time()) if now is None else now
    header = encode_segment(json.dumps({'alg': 'HS256', 'typ': 'JWT'}, separators=(',', ':')).encode())
    payload = encode_segment(json.dumps({
        'iss': credentials.key, 'sub': identity, 'nbf': now - 5, 'exp': now + TOKEN_TTL_SECONDS,
        'video': {'roomJoin': True, 'room': credentials.room, 'canPublish': True,
                  'canSubscribe': True, 'canPublishData': False, 'canPublishSources': ['microphone']},
    }, separators=(',', ':')).encode())
    message=f'{header}.{payload}'
    sig = encode_segment(hmac.new(credentials.secret.encode(), message.encode('ascii'), hashlib.sha256).digest())
    return f'{message}.{sig}'


def write_private_json(path: Path, data: object) -> None:
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as out:
        json.dump(data, out, separators=(',', ':'))
        out.write('\n')


def build_config(ports: Ports, topology: str = "loopback") -> dict:
    iface, cidr = (TESTNET_DEV, TESTNET_IP + "/32") if topology == "testnet" else ("lo", "127.0.0.0/8")
    return {
        'port': ports.signal, 'bind_addresses': ['127.0.0.1'],
        'rtc': {'tcp_port': ports.rtc_tcp, 'udp_port': ports.rtc_udp,
                'use_external_ip': False, 'enable_loopback_candidate': topology == 'loopback',
                'interfaces': {'includes': [iface]}, 'ips': {'includes': [cidr]}},
        'turn': {'enabled': False}, 'logging': {'level': 'error'},
    }


def server_command(server: Path, config: Path, keys: Path, ports: Ports, topology: str = "loopback") -> list[str]:
    # CLI options verified against 1.14.1 help-verbose; key only in 0600 file.
    return [str(server), '--config', str(config), '--key-file', str(keys),
            '--bind', '127.0.0.1', '--node-ip', TESTNET_IP if topology == 'testnet' else '127.0.0.1', '--port', str(ports.signal),
            '--udp-port', str(ports.rtc_udp), '--rtc.tcp_port', str(ports.rtc_tcp),
            *([] if topology == 'testnet' else ['--rtc.enable_loopback_candidate'])]


def build_env(private_dir: Path, inherited: dict[str, str] | None = None) -> dict[str, str]:
    inherited = dict(os.environ) if inherited is None else inherited
    # Intentionally do not inherit GitHub credentials, LD_PRELOAD, proxies, or service configs.
    return {'PATH': inherited.get('PATH', '/usr/bin:/bin'), 'HOME': str(private_dir),
            'TMPDIR': str(private_dir), 'LANG': 'C.UTF-8', 'LC_ALL': 'C.UTF-8',
            'NO_PROXY': '127.0.0.1,localhost', 'no_proxy': '127.0.0.1,localhost',
            'RUST_LOG': 'off', 'RUST_BACKTRACE': '0'}


def validate_loopback_interfaces(interfaces: list[tuple[int, str]]) -> None:
    if len(interfaces) != 1 or interfaces[0][1] != 'lo' or interfaces[0][0] <= 0:
        raise LabError('FAIL_NETWORK_NOT_LOOPBACK_ONLY')


def read_ip_json(*args: str) -> list:
    try:
        proc = subprocess.run([IP_COMMAND, '-j', *args], stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, check=True, timeout=3)
        result = json.loads(proc.stdout)
        if not isinstance(result, list): raise ValueError()
        return result
    except (OSError, ValueError, subprocess.SubprocessError):
        raise LabError('FAIL_TESTNET_TOPOLOGY_QUERY') from None


def validate_testnet_topology(links: list, addresses: list, v4_routes: list, v6_routes: list) -> None:
    # Only an unconnected kernel dummy device, not a veth/bridge/tunnel connected to a host.
    if len(links) != 2 or {link.get('ifname') for link in links} != {'lo', TESTNET_DEV}:
        raise LabError('FAIL_TESTNET_LINKS')
    dev = next(link for link in links if link['ifname'] == TESTNET_DEV)
    lo = next(link for link in links if link['ifname'] == 'lo')
    if (dev.get('linkinfo', {}).get('info_kind') != 'dummy' or dev.get('master') is not None
            or dev.get('link_netnsid') is not None or dev.get('link_index') is not None
            or 'UP' not in dev.get('flags', []) or 'LOOPBACK' not in lo.get('flags', [])
            or 'UP' not in lo.get('flags', [])):
        raise LabError('FAIL_TESTNET_LINK_TYPE')
    if len(addresses) != 2 or {entry.get('ifname') for entry in addresses} != {'lo', TESTNET_DEV}:
        raise LabError('FAIL_TESTNET_ADDRESSES')
    daddrs = next(entry.get('addr_info', []) for entry in addresses if entry['ifname'] == TESTNET_DEV)
    laddrs = next(entry.get('addr_info', []) for entry in addresses if entry['ifname'] == 'lo')
    def addr(entry): return (entry.get('family'), entry.get('local'), entry.get('prefixlen'))
    if ([addr(e) for e in daddrs] != [('inet', TESTNET_IP, 32)]
            or not {('inet', '127.0.0.1', 8)} <= {addr(e) for e in laddrs}
            or not {addr(e) for e in laddrs} <= {('inet', '127.0.0.1', 8), ('inet6', '::1', 128)}):
        raise LabError('FAIL_TESTNET_ADDRESSES')
    allowed_v4 = {'lo': {'127.0.0.0/8', '127.0.0.1', '127.0.0.1/32', '127.255.255.255'},
                  TESTNET_DEV: {TESTNET_IP, TESTNET_IP+'/32'}}
    has_local = False
    for route in v4_routes:
        dev = route.get('dev'); dst = route.get('dst')
        if (dst not in allowed_v4.get(dev, set()) or route.get('table') != 'local'
                or route.get('type') not in ('local', 'broadcast')
                or route.get('gateway') or route.get('via') or route.get('multipath')):
            raise LabError('FAIL_TESTNET_ROUTES')
        has_local |= dev == TESTNET_DEV and route.get('type') == 'local'
    if not has_local: raise LabError('FAIL_TESTNET_ROUTES')
    for route in v6_routes:
        if (route.get('dev') != 'lo' or route.get('dst') not in ('::1', '::1/128', 'ff00::/8')
                or route.get('table') != 'local' or route.get('type') not in ('local', 'multicast')
                or route.get('gateway') or route.get('via') or route.get('multipath')):
            raise LabError('FAIL_TESTNET_ROUTES')


def require_isolation(host_netns_inode: int, topology: str = 'loopback') -> None:
    if sys.platform != 'linux' or os.geteuid() == 0:
        raise LabError('FAIL_NONROOT_LINUX_REQUIRED')
    try:
        actual = os.stat('/proc/self/ns/net').st_ino
        if actual == host_netns_inode or host_netns_inode <= 0:
            raise LabError('FAIL_PRIVATE_NETWORK_NAMESPACE_REQUIRED')
        if topology == 'testnet':
            validate_testnet_topology(read_ip_json('-d', 'link', 'show'), read_ip_json('address', 'show'),
                read_ip_json('-4', 'route', 'show', 'table', 'all'), read_ip_json('-6', 'route', 'show', 'table', 'all'))
        elif topology == 'loopback':
            validate_loopback_interfaces(socket.if_nameindex())
        else: raise LabError('FAIL_UNKNOWN_TOPOLOGY')
    except OSError:
        raise LabError('FAIL_NETWORK_NAMESPACE_CAPABILITY') from None


def allocate_ports(topology: str = 'loopback') -> Ports:
    # Hold all sockets until selection is complete; private namespace has no other workers.
    sockets = []
    try:
        ports = []
        for index, kind in enumerate((socket.SOCK_STREAM, socket.SOCK_STREAM, socket.SOCK_DGRAM)):
            for _ in range(10):
                s = socket.socket(socket.AF_INET, kind)
                sockets.append(s)
                s.bind((TESTNET_IP if topology == 'testnet' and index > 0 else '127.0.0.1', 0))
                port = s.getsockname()[1]
                if port not in ports:
                    ports.append(port)
                    break
            else:
                raise LabError('FAIL_EPHEMERAL_PORT_ALLOCATION')
        return Ports(*ports)
    except OSError:
        raise LabError('FAIL_EPHEMERAL_PORT_ALLOCATION') from None
    finally:
        for s in sockets: s.close()


def sha256_file(path: Path) -> str:
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def extract_verified_server(archive: Path, dest: Path, expected_sha256: str = SERVER_SHA256) -> Path:
    if sha256_file(archive) != expected_sha256:
        raise LabError('FAIL_SERVER_ARCHIVE_DIGEST')
    # Extract only one expected regular member; never use extractall or shell execution.
    with tarfile.open(archive, 'r:gz') as tar:
        members = [member for member in tar.getmembers() if member.name == 'livekit-server']
        if len(members) != 1 or not members[0].isfile() or not (0 < members[0].size <= 200_000_000):
            raise LabError('FAIL_SERVER_ARCHIVE_MEMBER')
        member = tar.extractfile(members[0])
        if member is None:
            raise LabError('FAIL_SERVER_ARCHIVE_MEMBER')
        fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o700)
        with os.fdopen(fd, 'wb') as out, member:
            shutil.copyfileobj(member, out)
    return dest.resolve()


def parse_test_binary(cargo_json: Path) -> Path:
    found = set()
    with cargo_json.open(encoding='utf-8') as f:
        for line in f:
            try: message = json.loads(line)
            except json.JSONDecodeError: continue
            if not isinstance(message, dict): continue
            target = message.get('target', {})
            package_id = message.get('package_id', '')
            if (message.get('reason') == 'compiler-artifact' and target.get('name') == 'sfu_lab'
                    and 'test' in target.get('kind', []) and message.get('profile', {}).get('test') is True
                    and ('relayhush-media@' in package_id or '/crates/media#' in package_id)
                    and message.get('executable')):
                found.add(Path(message['executable']).resolve())
    if len(found) != 1:
        raise LabError('FAIL_EXACT_TEST_EXECUTABLE_SELECTION')
    binary = found.pop()
    if not binary.is_file() or not os.access(binary, os.X_OK):
        raise LabError('FAIL_EXACT_TEST_EXECUTABLE_SELECTION')
    return binary


def wait_ready(server: subprocess.Popen, port: int) -> None:
    deadline = time.monotonic() + READY_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        if server.poll() is not None:
            raise LabError('FAIL_SERVER_STARTUP')
        connection = http.client.HTTPConnection('127.0.0.1', port, timeout=1.0)
        try:
            connection.request('GET', '/')
            response = connection.getresponse()
            response.read(64)
            if response.status == 200 and server.poll() is None:
                return
        except (OSError, http.client.HTTPException):
            pass
        finally:
            connection.close()
        time.sleep(0.25)
    raise LabError('FAIL_SERVER_READY_TIMEOUT')


def validate_status(port: int, token: str) -> int:
    # Official v0 validation endpoint needs no serialized join_request. Only status,
    # never the response body/headers or exception message, escapes this function.
    connection = http.client.HTTPConnection('127.0.0.1', port, timeout=3.0)
    try:
        connection.request('GET', '/rtc/validate', headers={'Authorization': 'Bearer ' + token})
        return connection.getresponse().status
    except (OSError, http.client.HTTPException):
        raise LabError('FAIL_AUTH_VALIDATION_TRANSPORT') from None
    finally:
        connection.close()


def verify_authorization(port: int, a: str, b: str, invalid: str) -> None:
    # Reject unexpected statuses rather than hide auth errors beneath a Room timeout.
    for token in (a, b):
        status = validate_status(port, token)
        if status in (401, 403): raise LabError('FAIL_AUTH_VALIDATION_REJECTED')
        if status != 200: raise LabError('FAIL_AUTH_VALIDATION_OTHER_STATUS')
    if validate_status(port, invalid) not in (401, 403):
        raise LabError('FAIL_AUTH_NEGATIVE_CONTROL')


def classify_test_result(returncode: int, output: bytes) -> str:
    # Do NOT return output or library errors: they can include JWTs/SDP/path details.
    if returncode == 0:
        if (b'test actual_duplex_pcm_over_sfu ...' in output
                and b'test result: ok. 1 passed; 0 failed;' in output):
            return 'PASS' if b'SFU_LAB_OPUS_STATS_VERIFIED' in output else 'FAIL_TEST_EVIDENCE_INCOMPLETE'
        return 'FAIL_TEST_NOT_EXECUTED'
    for label in ('FAIL_PEER_CONNECTION_TIMEOUT', 'FAIL_PEER_CONNECTION_OTHER',
                  'FAIL_SDK_SIGNAL', 'FAIL_SDK_RTC', 'FAIL_SDK_INTERNAL', 'FAIL_SDK_ROOM'):
        if ('SFU_LAB_' + label).encode('ascii') in output:
            return label
    for clue, label in ((b'connect two actual clients', 'FAIL_OLD_CONNECT_DIAGNOSTIC'),
                        (b'publish actual audio track', 'FAIL_TRACK_PUBLISH'),
                        (b'subscribe to remote WebRTC audio', 'FAIL_REMOTE_SUBSCRIBE'),
                        (b'receive actual decoded samples', 'FAIL_DECODED_PCM'),
                        (b'expected_power=', 'FAIL_SPECTRAL_DISCRIMINATION'),
                        (b'codec stats prove audio/opus', 'FAIL_OPUS_STATS'),
                        (b'get actual RTP stats', 'FAIL_OPUS_STATS'),
                        (b'capture did not stall', 'FAIL_SOURCE_CAPTURE')):
        if clue in output:
            return label
    return 'FAIL_TEST'


def terminate_group(process: subprocess.Popen | None) -> None:
    if process is None: return
    # Only groups we explicitly created with start_new_session=True are targeted.
    try:
        os.killpg(process.pid, signal.SIGTERM)
    except ProcessLookupError:
        pass
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        pass
    # Also reap any descendants that survived parent exit or SIGTERM.
    try:
        os.killpg(process.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    try:
        process.wait(timeout=2)
    except subprocess.TimeoutExpired:
        raise LabError('FAIL_PROCESS_TEARDOWN') from None


def run(server_archive: Path, cargo_json: Path, host_netns_inode: int, topology: str = 'loopback') -> None:
    require_isolation(host_netns_inode, topology)
    binary = parse_test_binary(cargo_json)
    old_umask = os.umask(0o077)
    server = client = None
    def interrupted(_signum, _frame): raise LabError('FAIL_INTERRUPTED')
    old_signals = {sig: signal.signal(sig, interrupted) for sig in (signal.SIGINT, signal.SIGTERM)}
    try:
        with tempfile.TemporaryDirectory(prefix='relayhush-private-sfu-') as name:
            directory = Path(name)
            # Hash/extract within the private network namespace; no external traffic.
            server_path = extract_verified_server(server_archive, directory/'livekit-server')
            credentials = mint_credentials()
            ports = allocate_ports(topology)
            keys = directory/'keys.json'; config = directory/'config.json'
            write_private_json(keys, {credentials.key: credentials.secret})
            write_private_json(config, build_config(ports, topology))
            environment = build_env(directory)
            try:
                server = subprocess.Popen(server_command(server_path, config, keys, ports, topology),
                    cwd=directory, env=environment, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL, start_new_session=True)
                wait_ready(server, ports.signal)
                print('SFU_LAB_SERVER_READY (isolated TEST-NET dummy)' if topology == 'testnet' else 'SFU_LAB_SERVER_READY (isolated loopback)', flush=True)
                # Mint immediately before client startup, not during dependency downloads.
                client_env = environment | {
                    'RELAYHUSH_LAB_URL': f'ws://127.0.0.1:{ports.signal}',
                    'RELAYHUSH_LAB_TOKEN_A': mint_token(credentials, credentials.identity_a),
                    'RELAYHUSH_LAB_TOKEN_B': mint_token(credentials, credentials.identity_b),
                }
                # Correctly scoped token with a deliberately incorrect signing secret.
                invalid_credentials = Credentials(credentials.key, secrets.token_urlsafe(36),
                    credentials.room, credentials.identity_a, credentials.identity_b)
                verify_authorization(ports.signal, client_env['RELAYHUSH_LAB_TOKEN_A'],
                    client_env['RELAYHUSH_LAB_TOKEN_B'], mint_token(invalid_credentials, credentials.identity_a))
                print('SFU_LAB_AUTH_VALIDATED (two accepted, invalid signature rejected)', flush=True)
                output_file = directory/'client-output'
                fd = os.open(output_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
                with os.fdopen(fd, 'wb') as output:
                    client = subprocess.Popen([str(binary), TEST_NAME, '--exact', '--ignored', '--nocapture', '--test-threads=1'],
                        cwd=directory, env=client_env, stdin=subprocess.DEVNULL, stdout=output,
                        stderr=subprocess.STDOUT, start_new_session=True)
                    try: code=client.wait(timeout=CLIENT_TIMEOUT_SECONDS)
                    except subprocess.TimeoutExpired:
                        raise LabError('FAIL_TEST_DEADLINE') from None
                if server.poll() is not None: raise LabError('FAIL_SERVER_DURING_TEST')
                with output_file.open('rb') as output:
                    head = output.read(262_144)
                    output.seek(max(0, output_file.stat().st_size - 1_048_576))
                    result = classify_test_result(code, head + b'\n' + output.read(1_048_576))
                if result != 'PASS': raise LabError(result)
            finally:
                # A second shutdown signal must not interrupt first-signal cleanup.
                for sig in old_signals: signal.signal(sig, signal.SIG_IGN)
                try:
                    terminate_group(client)
                finally:
                    terminate_group(server)
        print('SFU_LAB_PASS: two remote decoded PCM spectra and correlated Opus RTP stats passed; teardown complete', flush=True)
    finally:
        for sig, old in old_signals.items(): signal.signal(sig, old)
        os.umask(old_umask)


def main() -> int:
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='operation',required=True)
    prep=sub.add_parser('prepare',help='Offline verification/extraction only; never starts the server')
    prep.add_argument('--archive',type=Path,required=True);prep.add_argument('--destination',type=Path,required=True)
    lab=sub.add_parser('run',help='Execute only inside an isolated non-root loopback network namespace')
    lab.add_argument('--archive',type=Path,required=True);lab.add_argument('--cargo-json',type=Path,required=True);lab.add_argument('--host-netns-inode',type=int,required=True)
    lab.add_argument('--topology', choices=('loopback','testnet'), default='loopback')
    args=parser.parse_args()
    try:
        if args.operation=='prepare':
            extract_verified_server(args.archive,args.destination)
            print(f'SFU_LAB_PREPARED: LiveKit {SERVER_VERSION}, pinned archive SHA-256 verified (no network test)')
        else:run(args.archive.resolve(),args.cargo_json.resolve(),args.host_netns_inode,args.topology)
        return 0
    except LabError as exc:
        print(f'SFU_LAB_{exc}',file=sys.stderr)
        return 1
    except Exception:
        # Never output exception details or subprocess output, even on failure.
        print('SFU_LAB_FAIL_PREPARATION_OR_RUNTIME',file=sys.stderr)
        return 1


if __name__ == '__main__': raise SystemExit(main())
