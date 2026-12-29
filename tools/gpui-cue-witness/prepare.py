"""Install a private test harness next to, never into, the unchanged ordinary member checkout."""
import ast, hashlib, os, shutil, subprocess as sp
from pathlib import Path
CANDIDATE='520fd3b2918e21ed5fa0a29bba8714acc965f462'
FILES={'scripts/run_two_peer_media_lab.py':'e08ac7111c34b52bec86bc1bfa6df3621ce1bb99a188c3f4a2ebaad7c082fdcf',
       'scripts/run_gpui_dm_voice.py':'7d933997938f60765edfc336c3b2f9540aa88bb371bbf72f4979f8d2102c7ed5',
       'scripts/run_isolated_native_gui_voice.sh':'54dac895277aed610d4bc9f49d7d80900a4f5003249ed2df71fd6824d5791b57',
       'scripts/gpui_fixture_controls.py':'656be56790f75ce48b7dc467af3cf8a555c4ea0f7c60a967529a87db3aed6278',
       'crates/platform/src/call_cues.rs':'d3322832b02b8dff2163afcfd046823ca80ba8ff1cdbbc9aba32203e339a99bb'}
def once(text,old,new):
    if text.count(old)!=1:raise ValueError('pinned harness anchor missing or ambiguous')
    return text.replace(old,new,1)
def transform(dm,sh):
    dm=once(dm,"scenario not in ('dm-relay','avatars')","scenario not in ('dm-relay','avatars','local-cues')")
    dm=once(dm,"if scenario=='dm-relay':\n","if scenario in ('dm-relay','local-cues'):\n")
    dm=once(dm,"                for r in ('a','b'):clients[r].login(users[r])",
        """                if scenario=='local-cues':
                    from gpui_cue_witness import restart_sound_off
                    clients['a']=restart_sound_off(clients['a'],desktop,root,envs['a'],processes)
                for r in ('a','b'):clients[r].login(users[r])""")
    start='                for member in clients.values():member.unmute()\n'
    end='                # The worker may disconnect the peer on the first leave; never press a stale button.\n'
    if dm.count(start)!=1 or dm.count(end)!=1:raise ValueError('pinned call scope changed')
    i,j=dm.index(start),dm.index(end)
    dm=dm[:i]+"""                a,b=clients['a'],clients['b']
                if scenario=='local-cues':
                    from gpui_cue_witness import exercise
                    cues_passed=exercise(clients,envs,processes,root)
                else:
"""+''.join('    '+line if line.strip() else line for line in dm[i:j].splitlines(keepends=True))+dm[j:]
    endtag="                print('GPUI_DM_CLEAN_LEAVE_BOTH_LEASES_REVOKED_AND_NAMED_CAPTURES_CLOSED',flush=True)"
    dm=once(dm,endtag,endtag+"\n                if scenario=='local-cues' and not cues_passed:raise LabError('FAIL_CUE_ORIGINAL_NUMERIC_WINDOW_RETAINED')")
    dm=once(dm,"choices=['dm-relay','avatars']","choices=['dm-relay','avatars','local-cues']")
    dm=once(dm,"if opts.scenario=='dm-relay' else 'GPUI_FRIEND_AVATAR_UI_PASS two ordinary explicit member windows, test art only'",
            "if opts.scenario=='dm-relay' else 'GPUI_FOUR_ORIGINAL_LOCAL_CUES_AFTER_SAVED_OFF_RESTART_PASS private_virtual_only' if opts.scenario=='local-cues' else 'GPUI_FRIEND_AVATAR_UI_PASS two ordinary explicit member windows, test art only'")
    sh=once(sh,'dm-relay|avatars)','dm-relay|avatars|local-cues)')
    sh=once(sh,'== dm-relay || "${9}" == avatars','== dm-relay || "${9}" == avatars || "${9}" == local-cues')
    ast.parse(dm);sp.run(['bash','-n'],input=sh,text=True,check=True)
    return dm,sh
def verify_sources(member):
    for path,sha in FILES.items():
        p=member/path
        if not p.is_file() or p.is_symlink() or hashlib.sha256(p.read_bytes()).hexdigest()!=sha:raise ValueError('member source drift')
def output_rate_only(text,rate):
    if rate==48000:return text
    if rate!=24000:raise ValueError('only unchanged 48k or source-native 24k null output')
    return once(text,'module-null-sink sink_name=out rate=48000 channels=1 channel_map=mono sink_properties=device.description=RH_LAB_OUT',
                'module-null-sink sink_name=out rate=24000 channels=1 channel_map=mono sink_properties=device.description=RH_LAB_OUT')
def install(rate):
    lab=Path(__file__).resolve().parent
    workspace=Path(os.environ['GITHUB_WORKSPACE']).resolve();src=Path.cwd().resolve()
    tmp=Path(os.environ['RUNNER_TEMP']).resolve()/f'rh-cue-probe-{rate}'
    if src!=workspace/'member' or lab!=workspace/'lab'/'tools'/'gpui-cue-witness' or tmp.exists():raise ValueError('disposable sibling checkout required')
    if sp.check_output(['git','rev-parse','HEAD'],text=True).strip()!=CANDIDATE or sp.check_output(['git','status','--porcelain']):raise ValueError('dirty or wrong ordinary source')
    verify_sources(src)
    tmp.mkdir(mode=0o700);shutil.copytree(src/'scripts',tmp/'scripts',ignore=shutil.ignore_patterns('__pycache__'))
    dm=tmp/'scripts'/'run_gpui_dm_voice.py';sh=tmp/'scripts'/'run_isolated_native_gui_voice.sh'
    newdm,newsh=transform(dm.read_text(),sh.read_text());dm.write_text(newdm);sh.write_text(newsh)
    pulse=tmp/'scripts'/'run_two_peer_media_lab.py';pulse.write_text(output_rate_only(pulse.read_text(),rate));ast.parse(pulse.read_text())
    for name in ('gpui_cue_witness.py','cue_score.py'):shutil.copyfile(lab/name,tmp/'scripts'/name)
    shutil.copyfile(lab/'refs.rs',tmp/'refs.rs');shutil.copyfile(src/'crates/platform/src/call_cues.rs',tmp/'call_cues.rs')
    sp.run(['rustc','--edition','2024','-D','warnings',str(tmp/'refs.rs'),'-o',str(tmp/'refs')],check=True)
    sp.run([str(tmp/'refs'),str(tmp/'known-cues')],check=True)
    sp.run(['/usr/bin/python3','-B','-m','unittest','discover','-s',str(lab),'-p','test_*.py'],
           check=True,env=os.environ|{'RH_ORIGINAL_CUE_REFS':str(tmp/'known-cues'),'RH_CUE_MEMBER_SOURCE':str(src)})
if __name__=='__main__':
    for rate in (48000,24000):install(rate)
