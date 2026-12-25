#!/usr/bin/env python3
"""Smoke real text-only executables; temporary local identities/db, no device access."""
import argparse
import json
import os
from pathlib import Path
import socket
import subprocess
import tempfile
import time
from urllib.error import HTTPError, URLError
from urllib.request import build_opener, ProxyHandler, Request


def require(value, explanation):
    if not value:
        raise RuntimeError(explanation)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--desktop', required=True, type=Path)
    p.add_argument('--server', required=True, type=Path)
    args = p.parse_args()
    desktop, server = args.desktop.resolve(), args.server.resolve()
    result = subprocess.run([desktop, '--self-check'], capture_output=True, text=True, timeout=15, check=True)
    require('native voice compiled: false' in result.stdout, 'package is not the text-only desktop build')
    print(result.stdout.strip())
    # Bind an ephemeral loopback port, release just before starting the private server.
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
    endpoint = f'http://127.0.0.1:{port}'
    opener = build_opener(ProxyHandler({}))

    def call(method, path, body=None, token=None, expected=200):
        headers = {'Content-Type': 'application/json'}
        if token:
            headers['Authorization'] = f'Bearer {token}'
        data = None if body is None else json.dumps(body).encode()
        req = Request(endpoint + path, data=data, method=method, headers=headers)
        try:
            with opener.open(req, timeout=3) as response:
                require(response.status == expected, f'{method} {path}: unexpected HTTP status')
                return json.load(response)
        except HTTPError as error:
            require(error.code == expected, f'{method} {path}: unexpected HTTP status {error.code}')
            return None

    with tempfile.TemporaryDirectory(prefix='relayhush-package-smoke-') as tmp:
        env = {k:v for k,v in os.environ.items() if not k.startswith('RELAYHUSH_')}
        env.update(RELAYHUSH_BIND=f'127.0.0.1:{port}', RELAYHUSH_DB=str(Path(tmp)/'smoke.sqlite'))
        process = subprocess.Popen([server], cwd=tmp, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            deadline = time.monotonic() + 20
            while True:
                require(process.poll() is None, 'release server exited before health check')
                try:
                    require(call('GET', '/health')['status'] == 'ok', 'invalid health response')
                    break
                except (URLError, TimeoutError, ConnectionError):
                    require(time.monotonic() < deadline, 'release server health timeout')
                    time.sleep(0.25)
            alice = call('POST', '/api/register', {'name':'Smoke Alice'})['token']
            bob = call('POST', '/api/register', {'name':'Smoke Bob'})['token']
            space = call('POST', '/api/spaces', {'name':'Smoke Room'}, alice)['id']
            base = f'/api/spaces/{space}'
            call('GET', base+'/messages', token=bob, expected=403)
            invite = call('POST', base+'/invite', {}, alice)['code']
            call('POST', '/api/join', {'code':invite}, bob)
            call('POST', base+'/messages', {'text':'Package smoke'}, alice)
            messages = call('GET', base+'/messages', token=bob)
            require(len(messages) == 1 and messages[0]['text'] == 'Package smoke', 'package text round-trip failed')
            print('Actual local executable server: health, invite, outsider denied, two identities and message round-trip passed')
        finally:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill(); process.wait(timeout=5)


if __name__ == '__main__':
    main()
