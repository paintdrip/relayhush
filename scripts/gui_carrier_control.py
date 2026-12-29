"""Disposable CPU-hosted A/B reference: only fixed virtual generators; never the release gate."""
from statistics import median
import time
from gui_mix_signal import check,expected_tracks,ratios
from run_sfu_loopback_lab import LabError
MARKS=((2,4),(12,14),(22,24),(32,34))

def expectation(arm,i):
    if arm not in ('carrier-sham','carrier-toggle') or type(i) is not int or not 0<=i<len(MARKS):raise ValueError('unknown fixed arm')
    return (arm=='carrier-toggle' and i!=0,arm=='carrier-toggle' and i in (1,3))

def verdict(pcm,base,muted):
    if type(muted) is not bool:raise ValueError('unknown expected state')
    wanted=expected_tracks(40,0 if muted else 35)|{('a_input',400):100,('b_input',700):100}
    def limits(v):return (0,.12) if v==0 else (.65,1.35) if v==100 else (.5*v/100,1.65*v/100)
    return {k:check(pcm[k],base[k],*limits(v)) for k,v in wanted.items()}

def run(arm,a,b,root,envs,processes,observer,baseline):
    from run_native_gui_mix_lab import open_mixer,set_level,verify_levels,close_mixer,measure_mix
    if observer is None or arm not in ('carrier-sham','carrier-toggle') or not getattr(a,'gpui_mix',False) or set(envs)!=set('abc'):
        raise LabError('FAIL_CARRIER_SHAM_SCOPE')
    open_mixer(a,'Casey');verify_levels(a,100,100)
    set_level(a,'Participant volume',100,40);set_level(a,'Stream volume',100,35);verify_levels(a,40,35)
    open_mixer(b,'Casey');verify_levels(b,100,100);close_mixer(b)
    base_time=time.monotonic(); failures=[]
    pairs=set(expected_tracks(40,35))|{('a_input',400),('b_input',700)}
    ref={p:baseline[p[0]][p[1]] for p in pairs}
    def deadline(seconds):
        target=base_time+seconds;time.sleep(max(0,target-time.monotonic()));now=time.monotonic()
        if not 0<=now-target<=.32:raise LabError('FAIL_CARRIER_CONTROL_MISSED_FIXED_TIME')
        return round((now-base_time)*1000)
    for i,(action_at,acquire_at) in enumerate(MARKS):
        change,mute=expectation(arm,i);act=deadline(action_at)
        a.verify_named_capture(True);b.verify_named_capture(True)
        label=lambda off:'Вернуть звук трансляции' if off else 'Приглушить трансляцию'
        a.node(label(not mute if change else mute)) # only read in the sham, never click somewhere else
        if change:a.click_label('Mute stream','MIX_MUTE_STREAM_CONTROL_NOT_VISIBLE')
        a.node(label(mute));verify_levels(a,40,35)
        begin=deadline(acquire_at);pcm,raw,clock=measure_mix(root,envs,processes,observer)
        rows={p:pcm[p[0]][p[1]] for p in pairs};outcome=verdict(rows,ref,mute)
        # Every fixed block has its own verdict; a later block cannot erase a failure.
        for (role,hz) in sorted(pairs):
            v=ratios(rows[role,hz],ref[role,hz]);good=outcome[role,hz]
            if not v:raise LabError('FAIL_CARRIER_CONTROL_INVALID_BASELINE')
            print(f'GPUI_CARRIER_CONTROL {arm} mark={i} action_ms={act} capture_ms={begin} stream_muted={int(mute)} {role}{hz} min={min(v):.2f} median={median(v):.2f} max={max(v):.2f} ok={int(good)}',flush=True)
            if not good:failures.append((i,role,hz))
        observer.report(('SHAM_' if arm=='carrier-sham' else 'REAL_')+str(i))
        del raw
    close_mixer(a)
    print(f'GPUI_CARRIER_CONTROL_COMPLETE {arm} fixed_acquisitions=4 original_out_of_bounds={len(failures)} no_audio_export',flush=True)
    return not failures
