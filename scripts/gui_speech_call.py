"""Three separate normal member apps. Offline original phrases only; no continuous test carriers or exported PCM."""
import time
import run_two_peer_media_lab as lab
from gui_speech_witness import acquire, match
from run_sfu_loopback_lab import LabError

MEMBERS=frozenset('abc')


def quiet(raw):
    import numpy as np
    if not isinstance(raw,bytes) or not 32000<=len(raw)<=48000*2*12 or len(raw)%2:
        raise LabError('FAIL_SPEECH_QUIET_SAMPLE')
    v=np.frombuffer(raw,dtype='<i2').astype(float)
    frames=len(v)//4800
    if not frames:return False
    # Reject even a short audible stretch, including an unrelated wrong phrase.
    return float(np.sqrt(np.mean(v*v)))<=18 and float(np.sqrt(np.mean(v[:frames*4800].reshape(-1,4800)**2,axis=1)).max())<=55 and float(np.abs(v).max())<=900


def judge_turn(sender,reference,pcm,heard,*,report=True):
    if sender not in MEMBERS or set(heard)!=MEMBERS-{sender} or any(type(v) is not bool for v in heard.values()):
        raise LabError('FAIL_SPEECH_EXPECTED_RECEIVERS')
    rows={};valid=True
    for role,expected in [(sender+'_input',True),*sorted(heard.items())]:
        if role not in pcm:raise LabError('FAIL_SPEECH_MISSING_RECEIVER')
        row=match(reference,pcm[role]);silent=quiet(pcm[role])
        ok=(row['hit'] and (role!=sender+'_input' or row['score']>=.83)) if expected else (not row['hit'] and silent)
        rows[role]=row['band_level'];valid=valid and ok
        if report:
            print(f'GPUI_SPEECH_ONLY_{sender.upper()}_TO_{role.upper()} expected={int(expected)} score={row["score"]:.2f} '
                  f'reversed_foil={row["foil"]:.2f} aligned_ms={row["offset_ms"]} level={row["band_level"]:.0f} quiet={int(silent)} ok={int(ok)}',flush=True)
    if not valid:
        if report:
            # Inspect only the first failed turn's already-captured private inputs.
            # Nothing here can retry, acquire input, unmute or change the full-phrase gate.
            from gui_speech_witness import section_matches
            for role in [sender+'_input',*(r for r in sorted(heard) if heard[r])]:
                try:
                    parts=section_matches(reference,pcm[role])
                    fields=' '.join(f'p{i}={int(v["hit"])}/{v["score"]:.2f}/{v["foil"]:.2f}/'
                                    + (str(v["lag_ms"]) if v["lag_ms"] is not None else "NA") for i,v in enumerate(parts,1))
                    print('GPUI_SPEECH_SAME_TURN_PARTS_'+sender.upper()+'_TO_'+role.upper()+' '+fields,flush=True)
                except (ValueError,TypeError,ArithmeticError):
                    print('GPUI_SPEECH_SAME_TURN_PARTS_UNKNOWN',flush=True)
        raise LabError('FAIL_GPUI_SPEECH_ONLY_ACTUAL_PATH_'+sender.upper())
    return rows


def check_prearmed(sender,sample,pcm,heard,reader,click,player,*,report=True):
    from gui_speech_witness import section_matches
    if (click is None or player is None or reader.clock.ready_at is None or sender not in MEMBERS or
            set(heard)!=MEMBERS-{sender} or not all(v is True for v in heard.values())):
        raise LabError('FAIL_PRIVATE_PREARM_MISSING_LISTEN_EDGE')
    delay=round(1000*(player-click));lead=round(1000*(click-reader.clock.ready_at))
    if not 1900<=lead<=2300 or not 350<=delay<=1100:raise LabError('FAIL_PRIVATE_PREARM_UNMATCHED_LISTEN_TIMING')
    if report:print(f'GPUI_PREARMED_LISTEN sender={sender} readers_before_click_ms={lead} player_after_click_ms={delay} original_scripted_silence_ms=1250',flush=True)
    valid=True
    for role in [sender+'_input',*sorted(heard)]:
        if role not in pcm:raise LabError('FAIL_PRIVATE_PREARM_MISSING_PATH')
        sections=section_matches(sample,pcm[role]);whole=match(sample,pcm[role]);times=reader.clock.summary(role,len(pcm[role]))
        if times is None or len(sections)!=3:raise LabError('FAIL_PRIVATE_PREARM_UNOBSERVED_WINDOW')
        if report:print(f'GPUI_PREARMED_ORIGINAL {sender}_to_{role} whole={whole["score"]:.2f} foil={whole["foil"]:.2f} first_bytes_ms={times[1]} parts='+','.join(f'{v["score"]:.2f}' for v in sections),flush=True)
        valid=valid and whole['hit'] and all(part['hit'] for part in sections)
    if not valid:raise LabError('FAIL_PRIVATE_PREARM_FIRST_UTTERANCE_OR_SECTION')


def consent_turn(people,root,envs,processes,sender,heard,open_mics,*,after_listen=None,prearmed=None,window=None,quiet_input=False):
    if (set(people)!=MEMBERS or set(open_mics)!=MEMBERS or any(type(v) is not bool for v in open_mics.values())
            or sender not in MEMBERS or set(heard)!=MEMBERS-{sender} or any(type(v) is not bool for v in heard.values())
            or (not open_mics[sender] and any(heard.values()))):
        raise LabError('FAIL_SPEECH_CONSENT_MATRIX')
    # A fixture may stimulate its own null sink while muted only to prove nobody hears it.
    # This never opens a microphone or changes a subscription.
    for role in sorted(MEMBERS):people[role].verify_named_capture(open_mics[role])
    time.sleep(.45)  # let the first-party local mute/deafen cue finish before the distinct speech experiment
    from gui_capture_clock import DeliveryClock
    clock=DeliveryClock()
    sample,pcm=acquire(root,envs,processes,sender,delivery_clock=clock,prearmed=prearmed,quiet_input=quiet_input)
    if prearmed is not None:check_prearmed(sender,sample,pcm,heard,prearmed,after_listen,clock.origin)
    try:
        if window is None:return judge_turn(sender,sample,pcm,heard)
        # At a Listen edge the ordinary reader is now prepared too. Its
        # capture and the independent resident window must both pass.
        from gui_speech_window import judge
        return judge(sample,pcm,clock,sender,heard,window)
    except LabError:
        if after_listen is not None and clock.origin is not None:
            elapsed=clock.origin-after_listen
            if 0<=elapsed<=20:print('GPUI_VIRTUAL_SPEECH_PLAYER after_listen_click_ms='+str(round(elapsed*1000))+' scripted_silence_ms=1250',flush=True)
        if sender+'_input' in pcm:clock.report('SPEECH_'+sender.upper(),[sender+'_input',*heard],len(pcm[sender+'_input']))
        raise


def listen_with_ready_readers(peer,people,root,envs,open_mics,turn,tag,other,who):
    """Arm the actual six virtual recorders before Listen, not after speech starts.

    The old cold virtual reader independently missed the beginning (including a
    no-WebRTC control). Keep the same action-to-stimulus timing and require the
    original full match plus every third, without retry or sample reconstruction.
    """
    from gui_ready_capture import ContinuousCapture
    for role in sorted(MEMBERS):people[role].verify_named_capture(open_mics[role])
    reader=ContinuousCapture(root,envs,seconds=10,inputs=True)
    try:
        ready=reader.arm()
        # The user-action edge is still at the original 2 s from recorder readiness.
        # Idle preparation happens *before* Listen; no extra delay after clicking.
        time.sleep(max(0.,ready+2.-time.monotonic()))
        since=time.monotonic()
        peer.click_label('Listen','LISTEN')
        return turn(tag+'_LISTEN_ONLY',other,after_listen=since,prearmed=reader,**{who:True,'c':True})
    finally:
        reader.close()


def check_local_gain(baseline,adjusted):
    import math
    raw=[side.get(r) for side in (baseline,adjusted) for r in 'ab']
    if any(type(n) not in (int,float) or not math.isfinite(n) or n<=0 for n in raw):
        raise LabError('FAIL_SPEECH_ZERO_OR_INVALID_BASELINE')
    ratio_a=adjusted['a']/baseline['a'];ratio_b=adjusted['b']/baseline['b']
    # Preserve both original absolute bounds. The simultaneous untouched B also
    # distinguishes a local 40% control from a common change at the sender.
    relative=ratio_a/ratio_b
    if not (.18<=ratio_a<=.68 and .60<=ratio_b<=1.55):raise LabError('FAIL_SPEECH_LOCAL_GAIN')
    if not .29<=relative<=.54:raise LabError('FAIL_SPEECH_SAME_TURN_LOCAL_GAIN')
    return ratio_a,ratio_b,relative


def run(controls,desktop,root,envs,processes,accounts,call,*,continuous=False,covered=False):
    if type(continuous) is not bool or type(covered) is not bool or (covered and continuous):raise LabError('FAIL_PRIVATE_READER_MODE')
    from run_native_gui_mix_lab import verify_call_members,verify_gui_endpoint_names
    from run_native_gui_voice_lab import choose_owned_fixture_defaults
    if set(accounts)!=MEMBERS or set(envs)!={'a','b'}:raise LabError('FAIL_SPEECH_THREE_MEMBERS')
    envs['c']=lab.start_pulse(root,'c',processes,gui_names=True)
    verify_gui_endpoint_names(envs['c']);choose_owned_fixture_defaults(envs['c'],'system-default')
    people={r:controls(r,desktop,root,envs[r],processes) for r in 'abc'}
    for gui in people.values():gui.bind_mixer_member(accounts['c']['user_id'])
    if len({g.proc.pid for g in people.values()})!=3:raise LabError('FAIL_SPEECH_DISTINCT_OWNED_GPUI_APPS')
    for role,g in people.items():g.login(accounts[role]);g.join_call(accounts[role],call)
    verify_call_members(call,accounts)
    for g in people.values():g.verify_named_capture(False)
    if covered:
        # Supplemental room only. Ordinary cold and edge-prearmed observations remain separate.
        from gui_speech_window import PrivateWindow
        with PrivateWindow(root,envs) as window:
            return _turns(people,root,envs,processes,accounts,call,continuous,window)
    return _turns(people,root,envs,processes,accounts,call,continuous,None)


def _turns(people,root,envs,processes,accounts,call,continuous,window):
    from run_native_gui_mix_lab import api
    raw=lab.capture(root,envs,processes,seconds=2,include_fixture_inputs=True)
    if set(raw)!={r+s for r in 'abc' for s in ('','_input')} or not all(quiet(v) for v in raw.values()):
        raise LabError('FAIL_SPEECH_NO_CARRIER_INITIAL_SILENCE')
    open_mics={r:False for r in 'abc'}
    def turn(stage,sender,*,after_listen=None,prearmed=None,quiet_input=False,**heard):
        print('GPUI_SPEECH_ONLY_PHASE '+stage,flush=True)
        return consent_turn(people,root,envs,processes,sender,heard,open_mics,after_listen=after_listen,prearmed=prearmed,window=window,quiet_input=quiet_input)
    a,b,c=(people[r] for r in 'abc')
    turn('ALL_JOIN_MUTED','a',b=False,c=False)
    for r,g in people.items():g.unmute();open_mics[r]=True
    turn('A_BASELINE','a',b=True,c=True);turn('B_BASELINE','b',a=True,c=True)
    baseline=turn('C_BASELINE','c',a=True,b=True)
    a.open_mix('Casey');a.set_level('Participant volume',100,40)
    adjusted=turn('C_A_HEARS_40_B_UNCHANGED','c',a=True,b=True)
    if window is not None:
        _,_,ordinary_relative=check_local_gain(baseline.original,adjusted.original)
        print(f'GPUI_RESIDENT_INDEPENDENT_ORDINARY_GAIN simultaneous={ordinary_relative:.3f}',flush=True)
    ratio_a,ratio_b,relative=check_local_gain(baseline,adjusted)
    print(f'GPUI_SPEECH_ONLY_C_LOCAL_GAIN a={ratio_a:.2f} b={ratio_b:.2f} simultaneous={relative:.3f}',flush=True)
    turn('A_STILL_HEARD_AFTER_CHANGING_C','a',b=True,c=True)
    a.click_label('Mute participant','MUTE_CASEY')
    turn('C_LISTENER_LOCAL_MUTE','c',a=False,b=True);turn('A_NOT_MUTED_BY_CASEY_CONTROL','a',b=True,c=True)
    a.click_label('Mute participant','RESTORE_CASEY');a.close_mix()
    turn('C_RESTORED_LOCALLY','c',a=True,b=True)
    for who,other in [('a','b'),('b','a')]:
        g=people[who];tag=who.upper()
        g.click_label('Deafen','DEAFEN');open_mics[who]=False
        turn(tag+'_DEAFEN_STOPS_OWN_VOICE',who,**{r:False for r in MEMBERS-{who}})
        turn(tag+'_DEAFEN_BLOCKS_INCOMING',other,**{who:False,'c':True})
        listen_with_ready_readers(g,people,root,envs,open_mics,turn,tag,other,who)
        turn(tag+'_LISTEN_DOES_NOT_OPEN_MIC',who,**{r:False for r in MEMBERS-{who}})
        g.unmute();open_mics[who]=True
        turn(tag+'_EXPLICIT_SPEECH_RESUME',who,**{r:True for r in MEMBERS-{who}})
    # Keep every original turn unchanged. The separate continuous endpoint mode
    # then adds a quieter independent fixture for each of the three active senders.
    if continuous:
        for sender in 'abc':
            turn('QUIET_QUARTER_LEVEL_'+sender.upper(),sender,quiet_input=True,
                 **{r:True for r in MEMBERS-{sender}})
        print('GPUI_QUIET_QUARTER_LEVEL_THREE_SENDERS_PASS original_speech_matcher no_gain_threshold_change',flush=True)
    extra_error=None
    try:a.verify_assisted_level()
    except (LabError,RuntimeError,ValueError,TypeError):
        extra_error=LabError('FAIL_GPUI_NATIVE_ASSISTIVE_RANGE_OR_RETAINED_FOCUS')
    # Only after the last original PCM result. Never wait for this status before a stimulus,
    # use it as evidence of hearing, or erase an independently failed range action.
    try:
        for g in people.values():g.node('На связи · Lobby',role_type='status bar',timeout=5)
        print('GPUI_NATIVE_ROOM_STATUS_SETTLED_AFTER_MEASURED_SPEECH_THREE_WINDOWS',flush=True)
    except (LabError,RuntimeError,ValueError,TypeError):
        print('FAIL_GPUI_NATIVE_RESUME_STATUS_AFTER_MEASURED_SPEECH',flush=True)
        if extra_error is None:extra_error=LabError('FAIL_GPUI_NATIVE_RESUME_STATUS_AFTER_MEASURED_SPEECH')
    for g in people.values():g.leave();g.verify_named_capture(False)
    deadline=time.monotonic()+15
    while time.monotonic()<deadline:
        try:
            for account in accounts.values():api('GET',call+'/route',token=account['token'],expected=403)
            break
        except LabError:time.sleep(.2)
    else:raise LabError('FAIL_SPEECH_OWNED_LEASE_TEARDOWN')
    print('GPUI_SPEECH_ONLY_THREE_REAL_CLIENTS_PASS no_continuous_carriers consent_mixer_duplex_both_resumes_leases_revoked virtual_not_WAN',flush=True)
    if extra_error:raise extra_error
    if continuous:print('GPUI_PREARMED_THREE_REAL_CLIENTS_19_TURNS_FIRST_UTTERANCE_AND_SECTIONS_PASS virtual_not_WAN',flush=True)
    if window is not None:print('GPUI_VIRTUAL_SIX_WHOLE_WINDOWS_19_ORIGINAL_TURNS_PASS',flush=True)
