#!/usr/bin/env python3
"""Two ordinary GPUI DMs over one self-contained ephemeral relay. No user endpoints or upload."""
import argparse
import os
from pathlib import Path
import re
import secrets
import signal
import subprocess
import tempfile
import time
import run_native_gui_voice_lab as gui
import run_two_peer_media_lab as lab
import run_sfu_loopback_lab as sfu
from run_sfu_loopback_lab import LabError
from run_dm_peer_lab import TURN_IP,TURN_PORT,MIN_RELAY,MAX_RELAY,verify_relay_signals
from gui_mix_signal import trace,check


# Same owner-scoped root class as the normal native GUI lab, not a new permitted socket.
DM_FIXTURE_PREFIX='rhgui-dm-'

def fixture_turn_config(secret,root):
    if not re.fullmatch(r'[A-Za-z0-9_-]{32,100}',secret) or not re.fullmatch(r'/tmp/[a-zA-Z0-9_-]+', str(root)):
        raise LabError('FAIL_GPUI_DM_FIXTURE_SCOPE')
    return (f'listening-ip={TURN_IP}\nrelay-ip={TURN_IP}\nlistening-port={TURN_PORT}\nmin-port={MIN_RELAY}\nmax-port={MAX_RELAY}\n'
            f'realm=relayhush-private-lab\nuse-auth-secret\nstatic-auth-secret={secret}\nfingerprint\nno-cli\nno-tls\nno-dtls\n'
            f'no-tcp-relay\nno-multicast-peers\nno-loopback-peers\nno-tcp\npidfile={root}/turn.pid\n'
            f'userdb={root}/turn.sqlite\nlog-file={root}/turn-private.log\nsimple-log\n')


def validate_routes(routes,users):
    wanted={r['user_id'] for r in users.values()}
    if (set(routes)!= {'a','b'} or not all(isinstance(row,dict) and row.get('route')=='relay'
            and isinstance(row.get('lease'),str) and row['lease'] and len(row.get('members',[]))==2
            and {m.get('user_id') for m in row['members']}==wanted and all(m.get('direct') is False for m in row['members'])
            for row in routes.values()) or routes['a']['lease']==routes['b']['lease']
            or not isinstance(routes['a'].get('route_epoch'),str) or not re.fullmatch(r'[A-Za-z0-9_-]{43}',routes['a']['route_epoch']) or routes['a']['route_epoch']!=routes['b'].get('route_epoch')):
        raise LabError('FAIL_GPUI_DM_AUTHENTICATED_RELAY_ROUTE')


def run(desktop_json,control_json,host_inode,scenario):
    if scenario not in ('dm-relay','avatars'):raise LabError('FAIL_GPUI_UNKNOWN_SOCIAL_SCENARIO')
    from gpui_fixture_controls import GpuiGui,start_private_accessibility
    sfu.require_isolation(host_inode,'testnet')
    start_private_accessibility()
    desktop=gui.exact_binary(desktop_json,'relayhush-desktop')
    control=gui.exact_binary(control_json,'relayhush-server')
    processes=[]
    def interrupt(*_):raise LabError('FAIL_GPUI_DM_INTERRUPTED')
    old=os.umask(0o077)
    previous={sig:signal.signal(sig,interrupt) for sig in (signal.SIGINT,signal.SIGTERM)}
    try:
        with tempfile.TemporaryDirectory(prefix=DM_FIXTURE_PREFIX,dir='/tmp') as tmp:
            root=Path(tmp)
            try:
                def start(argv,env):return lab.spawn(processes,argv,env,root)
                base=sfu.build_env(root)
                result=subprocess.run([str(desktop),'--self-check'],env=base,cwd=root,
                                      capture_output=True,timeout=10)
                if result.returncode or b'native voice compiled: true' not in result.stdout or b'GPUI workbench compiled: true' not in result.stdout:
                    raise LabError('FAIL_GPUI_DM_ORDINARY_NATIVE_BINARY')
                turn=None;route_env={}
                if scenario=='dm-relay':
                    secret=secrets.token_urlsafe(36)
                    cfg=root/'turn.conf';cfg.write_text(fixture_turn_config(secret,root))
                    turn=start(['turnserver','-c',str(cfg)],base)
                    route_env={'RELAYHUSH_TURN_URL':f'turn:{TURN_IP}:{TURN_PORT}?transport=udp','RELAYHUSH_TURN_SHARED_SECRET':secret}
                server=start([str(control)],base|route_env|{'RELAYHUSH_BIND':'127.0.0.1:8080','RELAYHUSH_DB':str(root/'dm.sqlite')})
                deadline=time.monotonic()+12
                while time.monotonic()<deadline:
                    if (turn and turn.poll() is not None) or server.poll() is not None:raise LabError('FAIL_GPUI_DM_PRIVATE_SERVICES')
                    try:
                        if gui.api('GET','/health')=={'status':'ok'}:break
                    except LabError:pass
                    time.sleep(.15)
                else:raise LabError('FAIL_GPUI_DM_PRIVATE_CONTROL_READY')
                users,_=gui.setup_members() # group provisioned for sign-in; not used for this call
                au,bu=(users[r]['user_id'] for r in ('a','b'));at,bt=(users[r]['token'] for r in ('a','b'))
                gui.api('POST','/api/friends/request',{'user_id':bu},at)
                gui.api('POST','/api/friends/respond',{'user_id':au,'accept':True},bt)
                envs={r:lab.start_pulse(root,r,processes,gui_names=True) for r in ('a','b')}
                for r,f in [('a',400),('b',700)]:
                    gui.verify_gui_endpoint_names(envs[r]);gui.choose_owned_fixture_defaults(envs[r],'system-default')
                    if scenario=='dm-relay':lab.tone(root,r,envs[r],processes,f,seconds=300)
                clients={r:GpuiGui(r,desktop,root,envs[r],processes) for r in ('a','b')}
                for r in ('a','b'):clients[r].login(users[r])
                if scenario=='avatars':
                    from gpui_avatar_fixture import run as verify_avatars
                    verify_avatars(clients['a'],clients['b'],users,root)
                    return
                for r,n,peer in [('a','Jules',bu),('b','Morgan',au)]:
                    print('GPUI_DM_OPEN_CONTACT_LIST_'+r.upper(),flush=True)
                    clients[r].press('Контакты')
                    print('GPUI_DM_OPEN_SPECIFIC_CONTACT_'+r.upper(),flush=True)
                    clients[r].press(f'Открыть личный чат: {n} (#{peer})')
                    clients[r].node('Войти в звонок')
                # Only read the established DM, do not manufacture one through the control API.
                def dm(peer,token):
                    hits=[r['id'] for r in gui.api('GET','/api/spaces',token=token) if r.get('kind')=='dm' and r.get('peer_user_id')==peer]
                    if len(hits)!=1:raise LabError('FAIL_GPUI_DM_OPEN_NOT_CONFIRMED')
                    return hits[0]
                room=dm(bu,at)
                if room!=dm(au,bt):raise LabError('FAIL_GPUI_DM_DIFFERENT_ROOM')
                call=f'/api/spaces/{room}/call'
                for r in ('a','b'):
                    if gui.api('GET',call+'/route',token=users[r]['token'],allow_missing_route=True) is not None:
                        raise LabError('FAIL_GPUI_DM_OPEN_STARTED_CALL_WITHOUT_CONSENT')
                print('GPUI_DM_BOTH_REAL_CONTACT_WINDOWS_OPENED_SAME_DM_NO_CALL_YET',flush=True)
                for r in ('a','b'):clients[r].press('Войти в звонок')
                for r in ('a','b'):clients[r].node('Включить микрофон',timeout=35)
                validate_routes({r:gui.api('GET',call+'/route',token=users[r]['token']) for r in ('a','b')},users)
                verify_relay_signals(gui.api('GET',call+'/events?after=0',token=at),bu,'answer')
                verify_relay_signals(gui.api('GET',call+'/events?after=0',token=bt),au,'offer')
                for member in clients.values():member.verify_named_capture(False)
                silence=lab.capture(root,envs,processes)
                for r,f,own in [('a',700,400),('b',400,700)]:lab.verify_audio(silence[r],f,own,True)
                print('GPUI_DM_REAL_RELAY_ONLY_CANDIDATES_BOTH_MEMBERS_SILENT_BY_DEFAULT',flush=True)
                for member in clients.values():member.unmute()
                time.sleep(2)
                pcm=lab.capture(root,envs,processes,include_fixture_inputs=True)
                ref={}
                for r,f,own in [('a',700,400),('b',400,700)]:
                    ref[r]=trace(pcm[r],f);lab.verify_audio(pcm[r],f,own)
                    if min(ref[r])<=40:raise LabError('FAIL_GPUI_DM_UNSTABLE_DUPLEX_REFERENCE')
                # All diagnostics address these four invented, isolated signals only.
                signal_roles=(('a',700),('b',400),('a_input',400),('b_input',700))
                base_raw=pcm
                print('GPUI_DM_ACTUAL_TWO_NATIVE_PROCESSES_RECEIVED_DISTINCT_DUPLEX_OPUS',flush=True)
                def phase(which,a_hears,b_hears):
                    pcm=lab.capture(root,envs,processes,include_fixture_inputs=True)
                    wrong=[r for r,f,on in [('a',700,a_hears),('b',400,b_hears)]
                           if not check(trace(pcm[r],f),ref[r],*( (.55,1.45) if on else (0,.12) ))]
                    if wrong:
                        # Keep the original result. No reconnect, automatic mic or second attempt.
                        from gui_mix_signal import ratios
                        from gui_mix_spectrum import fingerprint
                        from statistics import median
                        try:
                            for role,hz in signal_roles:
                                blocks=ratios(trace(pcm[role],hz),trace(base_raw[role],hz))
                                now=fingerprint(pcm[role],(hz,))[hz]
                                old=fingerprint(base_raw[role],(hz,))[hz]
                                if blocks:
                                    print(f'GPUI_DM_EXACT_FAILED_WINDOW {which} {role}{hz} '
                                          f'fixed={min(blocks):.2f}/{median(blocks):.2f}/{max(blocks):.2f} '
                                          f'band_rms={now["rms"]:.0f}/{old["rms"]:.0f} peak_hz={now["hz"]:.1f} '
                                          f'windows={now["windows"]}',flush=True)
                        except (ValueError,TypeError,KeyError,ArithmeticError):
                            print('GPUI_DM_SPECTRUM_UNKNOWN_ORIGINAL_FAILURE_RETAINED',flush=True)
                        if a_hears and b_hears:
                            from gui_speech_witness import while_both_open
                            while_both_open(root,envs,processes,clients.values(),supplemental=True)
                        raise LabError('FAIL_GPUI_DM_'+which+'_'+wrong[0].upper())
                    print('GPUI_DM_RECEIVED_'+which,flush=True)
                a,b=clients['a'],clients['b']
                a.press('Выключить звук');a.node('Включить звук');a.verify_named_capture(False)
                phase('DEAFEN_STOPS_BOTH_DIRECTIONS',False,False)
                a.press('Включить звук');a.node('Включить микрофон');a.verify_named_capture(False)
                phase('LISTEN_ONLY_NEVER_REOPENS_MIC',True,False)
                a.unmute();phase('EXPLICIT_MIC_RESUMES_DUPLEX',True,True)
                from gui_speech_witness import while_both_open
                while_both_open(root,envs,processes,clients.values(),supplemental=False)
                a.mute();phase('INDIVIDUAL_MUTE_OTHER_SIDE_STILL_AUDIBLE',True,False)
                # The worker may disconnect the peer on the first leave; never press a stale button.
                a.press('Завершить звонок');a.node('Войти в звонок')
                deadline=time.monotonic()+15
                while time.monotonic()<deadline:
                    if gui.api('GET',call+'/route',token=bt,allow_missing_route=True) is None:break
                    try:b.press('Завершить звонок',timeout=.4);break
                    except LabError as e:
                        if str(e)!='FAIL_GPUI_REQUIRED_OWNED_CONTROL':raise
                    time.sleep(.2)
                gui.wait_revoked(call,users)
                for member in clients.values():member.verify_named_capture(False)
                print('GPUI_DM_CLEAN_LEAVE_BOTH_LEASES_REVOKED_AND_NAMED_CAPTURES_CLOSED',flush=True)
            finally:
                for sig in previous:signal.signal(sig,signal.SIG_IGN)
                for p in reversed(processes):sfu.terminate_group(p)
    finally:
        for sig,fn in previous.items():signal.signal(sig,fn)
        os.umask(old)


if __name__=='__main__':
    args=argparse.ArgumentParser()
    args.add_argument('--desktop-json',type=Path,required=True);args.add_argument('--control-json',type=Path,required=True)
    args.add_argument('--host-netns-inode',type=int,required=True)
    args.add_argument('--scenario',choices=['dm-relay','avatars'],default='dm-relay')
    opts=args.parse_args()
    try:
        run(opts.desktop_json,opts.control_json,opts.host_netns_inode,opts.scenario)
        print('GPUI_DIRECT_RELAY_VOICE_PASS private TEST-NET/virtual devices only; no external WAN or physical claims'
              if opts.scenario=='dm-relay' else 'GPUI_FRIEND_AVATAR_UI_PASS two ordinary explicit member windows, test art only',flush=True)
    except LabError as e:raise SystemExit(str(e)) from None
    except Exception:raise SystemExit('FAIL_GPUI_DM_UNEXPECTED_FIXTURE_ERROR') from None
