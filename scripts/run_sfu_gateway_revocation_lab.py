#!/usr/bin/env python3
"""Actual three native peers through the production SFU gateway and isolated veth.
No public uplink, actual member accounts/tokens only, private fixture logs."""
import argparse,hashlib,hmac,http.client,json,os,signal,socket,subprocess,tempfile,time
from pathlib import Path
import run_sfu_loopback_lab as sfu
import run_two_peer_media_lab as lab
import run_authorized_two_peer_media_lab as auth
import run_participant_mix_media_lab as topology
from run_sfu_loopback_lab import LabError

def binary_from(path):
    candidates=set()
    for line in path.read_text().splitlines():
        try:r=json.loads(line)
        except ValueError:continue
        if r.get('reason')=='compiler-artifact' and r.get('target',{}).get('name')=='sfu_gateway_revocation' and r.get('profile',{}).get('test') is True and r.get('executable'):
            candidates.add(Path(r['executable']).resolve())
    if len(candidates)!=1:raise LabError('FAIL_GATEWAY_EXACT_TEST_BINARY')
    return candidates.pop()

def run(archive,cargo_json,control_json,host_inode,uid,gid):
    topology.validate_topology(host_inode)
    if uid<=0 or gid<=0:raise LabError('FAIL_GATEWAY_NONROOT_UID')
    binary=binary_from(cargo_json);control=auth.control_binary_from_cargo(control_json)
    processes=[];old=os.umask(0o077)
    def interrupted(*_):raise LabError('FAIL_GATEWAY_INTERRUPTED')
    handlers={x:signal.signal(x,interrupted) for x in (signal.SIGINT,signal.SIGTERM)}
    def spawn(argv,env,cwd,role=None,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL):
        prefix=[] if role is None else ['ip','netns','exec','rh-'+role]
        prefix+=['setpriv',f'--reuid={uid}',f'--regid={gid}','--clear-groups','--no-new-privs','--']
        return lab.spawn(processes,prefix+list(map(str,argv)),env,cwd,stdout=stdout,stderr=stderr)
    try:
        with tempfile.TemporaryDirectory(prefix='rh-revoke-',dir='/tmp') as tmp:
            root=Path(tmp);os.chown(root,uid,gid)
            try:
                # Reserve distinct loopback and bridge ports; all interfaces and
                # routes already verified non-uplink by topology.validate_topology.
                ports=topology.allocate_ports()
                sockets=[]
                try:
                    for host in ('127.0.0.1','192.0.2.1'):
                        s=socket.socket();s.bind((host,0));sockets.append(s)
                    control_port,public_port=[s.getsockname()[1] for s in sockets]
                    if len({ports.signal,ports.rtc_tcp,ports.rtc_udp,control_port,public_port})!=5:raise LabError('FAIL_GATEWAY_PORT_COLLISION')
                finally:
                    for s in sockets:s.close()
                creds=sfu.mint_credentials()
                server=sfu.extract_verified_server(archive,root/'livekit-server')
                keys,config=root/'keys.json',root/'config.json'
                sfu.write_private_json(keys,{creds.key:creds.secret})
                cfg=sfu.build_config(ports,'testnet');cfg['rtc']['interfaces']={'includes':['rhbr0']};cfg['rtc']['ips']={'includes':['192.0.2.1/32']}
                # The actual LiveKit signal endpoint is NOT reachable on the veth.
                cfg['bind_addresses']=['127.0.0.1'];sfu.write_private_json(config,cfg)
                for f in (server,keys,config):os.chown(f,uid,gid)
                sf=spawn([server,'--config',config,'--key-file',keys,'--bind','127.0.0.1','--node-ip','192.0.2.1','--port',ports.signal,'--udp-port',ports.rtc_udp,'--rtc.tcp_port',ports.rtc_tcp],sfu.build_env(root),root)
                sfu.wait_ready(sf,ports.signal)
                client_url=f'ws://127.0.0.1:{control_port}'
                ctrl_env=sfu.build_env(root)|{'RELAYHUSH_BIND':f'127.0.0.1:{control_port}','RELAYHUSH_DB':str(root/'control.sqlite'),'RELAYHUSH_LIVEKIT_URL':client_url,'RELAYHUSH_LIVEKIT_UPSTREAM':f'ws://127.0.0.1:{ports.signal}','RELAYHUSH_LIVEKIT_KEY':creds.key,'RELAYHUSH_LIVEKIT_SECRET':creds.secret}
                def start_control():
                    proc=spawn([control],ctrl_env,root)
                    deadline=time.monotonic()+15
                    while time.monotonic()<deadline:
                        if proc.poll() is not None:raise LabError('FAIL_GATEWAY_CONTROL_START')
                        try:
                            if auth.control_request(control_port,'GET','/health')=={'status':'ok'}:return proc
                        except LabError:pass
                        time.sleep(.1)
                    raise LabError('FAIL_GATEWAY_CONTROL_READY')
                sv=start_control()
                edge=spawn(['socat',f'TCP4-LISTEN:{public_port},bind=192.0.2.1,reuseaddr,fork',f'TCP4:127.0.0.1:{control_port}'],sfu.build_env(root),root)
                proxies=[]
                for r in 'abc':
                    cwd=root/r;cwd.mkdir(mode=0o700);os.chown(cwd,uid,gid)
                    proxies.append(spawn(['socat',f'TCP4-LISTEN:{control_port},bind=127.0.0.1,reuseaddr,fork',f'TCP4:192.0.2.1:{public_port}'],sfu.build_env(cwd),cwd,r))
                time.sleep(.3)
                if any(p.poll() is not None for p in [edge,*proxies]):raise LabError('FAIL_GATEWAY_EDGE_PROXY')
                def api(path,body=None,token=None,expected=200):
                    return auth.control_request(control_port,'GET' if body is None else 'POST',path,body,token,expected)
                accounts={r:api('/api/register',{'name':'Private '+r}) for r in 'abc'}
                group=api('/api/spaces',{'name':'Private revocation'},accounts['a']['token'])['id']
                for r in 'bc':
                    code=api(f'/api/spaces/{group}/invite',{},accounts['a']['token'])['code']
                    api('/api/join',{'code':code},accounts[r]['token'])
                child=api(f'/api/spaces/{group}/channels',{'name':'Private voice','kind':'voice'},accounts['a']['token'])['id']
                call=f'/api/spaces/{child}/call'
                leases={};tokens={};identities={}
                for r in 'abc':
                    leases[r]=auth.private_token(api(call+'/join',{},accounts[r]['token'])['lease'])
                def grant(r):
                    result=api(call+'/token',{'lease':leases[r],'mode':'sfu'},accounts[r]['token'])
                    identities[r]=f"user-{accounts[r]['user_id']}."+hashlib.sha256(leases[r].encode()).hexdigest()[:32]
                    tokens[r]=auth.verify_grant(result,client_url,creds.key,creds.secret,identities[r],child,int(time.time()))
                for r in 'abc':grant(r)
                marks=root/'marks';marks.mkdir(mode=0o700);os.chown(marks,uid,gid)
                children=[]
                for r in 'abc':
                    cwd=root/r
                    env=sfu.build_env(cwd)|{'RH_REVOKE_ROLE':r,'RH_REVOKE_URL':client_url,'RH_REVOKE_TOKEN':tokens[r],'RH_REVOKE_DIR':str(marks),'RH_REVOKE_DIRECT':f'192.0.2.1:{ports.signal}',**{'RH_REVOKE_'+k.upper():identities[k] for k in 'abc'}}
                    with (cwd/'peer.log').open('wb') as log:
                        child_proc=spawn([binary,'real_gateway_revocation_peer','--exact','--ignored','--test-threads=1','--nocapture'],env,cwd,r,stdout=log,stderr=subprocess.STDOUT)
                    children.append(child_proc)
                active=[sf,sv,edge,*proxies,*children]
                lab.wait_markers(marks,[f'{r}-baseline' for r in 'abc'],active,'GATEWAY_BASELINE')
                print('GATEWAY_THREE_AUTHENTICATED_NATIVE_PEERS_FRESH_OPUS_AND_REFRESH_PASS direct_upstream_inaccessible',flush=True)
                def keep_survivors():
                    for r in 'ab':
                        api(call+'/heartbeat',{'lease':leases[r]},accounts[r]['token'])
                keep_survivors()
                api(call+'/leave',{'lease':leases['c']},accounts['c']['token'])
                api(call+'/token',{'lease':leases['c'],'mode':'sfu'},accounts['c']['token'],403)
                lab.mark(marks,'left-c')
                lab.wait_markers(marks,['c-revoked','a-after-leave','b-after-leave'],active,'GATEWAY_LEAVE')
                print('GATEWAY_SERVER_EVICTS_ACTIVE_PEER_OLD_AND_REFRESHED_REPLAY_DENIED_SURVIVORS_DUPLEX_SAME_SID_PASS',flush=True)
                leases['c']=auth.private_token(api(call+'/join',{},accounts['c']['token'])['lease']);grant('c')
                for name,value in [('c2-token',tokens['c']),('c2-identity',identities['c'])]:
                    path=marks/name
                    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
                    with os.fdopen(fd,'w') as f:f.write(value)
                    os.chown(path,uid,gid)
                lab.mark(marks,'c2-ready')
                lab.wait_markers(marks,['c2-connected','a-new-c','b-new-c'],active,'GATEWAY_REJOIN')
                print('GATEWAY_FRESH_LEASE_NEW_IDENTITY_REJOIN_SURVIVORS_UNINTERRUPTED_PASS',flush=True)
                deadline=time.monotonic()+105
                while time.monotonic()<deadline and not (marks/'c2-expired').exists():
                    if any(p.poll() is not None for p in [sf,sv,edge,*proxies,*children[:2]]):raise LabError('FAIL_GATEWAY_EXPIRY_PROCESS')
                    keep_survivors()
                    # No C2 API requests. A/B lease renewal every 20 seconds;
                    # the final expiry interval has no request to SFU cleanup.
                    until=min(deadline,time.monotonic()+20)
                    while time.monotonic()<until and not (marks/'c2-expired').exists():time.sleep(.25)
                if not (marks/'c2-expired').exists():raise LabError('FAIL_GATEWAY_EXPIRY')
                lab.wait_markers(marks,['a-after-expiry','b-after-expiry'],[sf,sv,edge,*proxies,*children[:2]],'GATEWAY_EXPIRY_AUDIO')
                print('GATEWAY_EXPIRED_LIVE_LEASE_EVICTED_AND_BOTH_STALE_TOKENS_DENIED_SURVIVORS_DUPLEX_PASS',flush=True)
                sfu.terminate_group(sv)
                sv=start_control()
                lab.mark(marks,'restart-control')
                lab.wait_markers(marks,['a-after-restart','b-after-restart'],[sf,sv,edge,*proxies], 'GATEWAY_RESTART')
                if any(p.wait(timeout=15)!=0 for p in children):raise LabError('FAIL_GATEWAY_PEER_RESULT')
                print('GATEWAY_CONTROL_RESTART_EVICTS_ISSUED_IDENTITIES_REPLAY_DENIED_PASS',flush=True)
            finally:
                for p in reversed(processes):sfu.terminate_group(p)
        print('SFU_GATEWAY_REVOCATION_LAB_PASS no_physical_devices_or_WAN',flush=True)
    finally:
        for sig,h in handlers.items():signal.signal(sig,h)
        os.umask(old)

if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('archive','cargo-json','control-json'):p.add_argument('--'+n,type=Path,required=True)
    for n in ('host-netns-inode','uid','gid'):p.add_argument('--'+n,type=int,required=True)
    a=p.parse_args()
    try:run(a.archive,a.cargo_json,a.control_json,a.host_netns_inode,a.uid,a.gid)
    except LabError as e:raise SystemExit(str(e))
    except (OSError,ValueError,TypeError,KeyError,subprocess.SubprocessError):raise SystemExit('FAIL_PRIVATE_SFU_GATEWAY_FIXTURE')
