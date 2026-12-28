#!/usr/bin/env python3
"""Private test-only HTTP relay with one observable bounded response pause."""
import argparse
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import re
import time

# Only this verified TEST-NET bridge. Never a general/public forward proxy.
UPSTREAM='192.0.2.1'
PORT=8080
CALL_PATH=re.compile(r'/api/spaces/[1-9][0-9]*/call/(?:join|route|heartbeat|leave|relay|signal|consent|events\?after=[0-9]+)\Z')

def run(markers):
    if set(os.listdir('/sys/class/net')) != {'lo','rhpeer0'}:
        raise RuntimeError('PRIVATE_PROXY_NAMESPACE_REQUIRED')
    routes=Path('/proc/net/route').read_text().splitlines()[1:]
    if any(row.split()[1]=='00000000' for row in routes):
        raise RuntimeError('PRIVATE_PROXY_NO_DEFAULT_ROUTE_REQUIRED')
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*_): pass
        def do_GET(self): self.relay()
        def do_POST(self): self.relay()
        def relay(self):
            if not CALL_PATH.fullmatch(self.path) or not self.headers.get('Authorization','').startswith('Bearer '):
                self.send_error(403);return
            conn=http.client.HTTPConnection(UPSTREAM,PORT,timeout=1)
            try:
                size=int(self.headers.get('Content-Length','0'))
                if not 0<=size<=65536 or self.headers.get('Transfer-Encoding'):
                    self.send_error(400);return
                body=self.rfile.read(size) if size else None
                headers={'Authorization':self.headers['Authorization'],'Content-Type':'application/json'}
                conn.request(self.command,self.path,body=body,headers=headers)
                result=conn.getresponse();data=result.read(2*1024*1024+1)
                if len(data)>2*1024*1024: raise ValueError()
                if self.command=='GET' and self.path.endswith('/route') and (markers/'hold-a-route').is_file():
                    try:
                        with (markers/'a-route-paused').open('xb') as f:f.write(b'ok')
                    except FileExistsError:pass
                    else:
                        end=time.monotonic()+1.85
                        while not (markers/'release-a-route').is_file() and time.monotonic()<end:
                            time.sleep(.005)
                        (markers/'a-route-released').write_bytes(b'ok')
                self.send_response(result.status)
                self.send_header('Content-Type','application/json')
                self.send_header('Content-Length',str(len(data)))
                self.send_header('Connection','close')
                self.end_headers();self.wfile.write(data)
            except (OSError,ValueError,http.client.HTTPException):
                # No raw HTTP data, token or exception text in logs.
                try:self.send_error(502)
                except OSError:pass
            finally:conn.close()
    with ThreadingHTTPServer(('127.0.0.1',PORT),Handler) as server:
        server.daemon_threads=True
        server.serve_forever(poll_interval=.1)
if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--markers',type=Path,required=True)
    arg=p.parse_args();run(arg.markers.resolve())
