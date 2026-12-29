"""One reviewed assignment in an ephemeral build; no observer, SDK rewrite or member-side switch."""
from pathlib import Path
import ast, hashlib, json, os, shutil, subprocess, sys
HERE=Path(__file__).resolve().parent
SOURCE='6fa79612ea991a0719d5618861b611b6b3181d68'
STOCK='53a1ad05d02ca78d4d79a4029d9d5a629745a71495bf210f71780874764d48cd'
FIXED='2892dee2890875a3ed6f3a2ff7054687a626f5d0681ce1698827c445cca2195d'
REL='src/peer_connection_factory.cpp'
HASH={
    'gui_speech_window.py':'699032202acaf2018c81e4303a592ada88f99299439366a4d60d64103d3ffdd1',
    'gui_speech_call.py':'99b327bff5749593c32ff5ccb0b915877f6622e4b3bb97e822ffb7fb62d83fe7',
    'gui_speech_witness.py':'7564deae2af54d6e46940e3e5672316ec87b7c4885dc74507a0baf2b22d275a7',
    'run_isolated_gpui_mix.sh':'ac3d0727af199380a56d4bfbd891b750b0fc83991d6a5fa0bd0c70b7edc4ef82',
    'run_native_gui_mix_lab.py':'e47becf6a3c57852d9c64f2b544fa3e06397e43bbbaa68aba781ca169e65ea9d',
    'run_two_peer_media_lab.py':'e08ac7111c34b52bec86bc1bfa6df3621ce1bb99a188c3f4a2ebaad7c082fdcf',
    'prepare_participant_gain_source.py':'fb6aa3bcd7cc6bd8ed821926c3437018677d3ec983e3bfc721feef7d85533fbf',
}
def digest(b):return hashlib.sha256(b).hexdigest()
def require(value,msg):
    if not value:raise ValueError(msg)
def once(data,before,after):
    require(data.count(before)==1,'unique expected literal missing')
    return data.replace(before,after,1)
def apply_cpp(data,mode):
    require(mode in ('stock','candidate') and digest(data)==STOCK,'unrecognized reviewed bridge')
    group=b'  audio_options.echo_cancellation = true;\n  audio_options.auto_gain_control = true;\n  audio_options.noise_suppression = true;'
    require(data.count(group)==1,'unrecognized processing setup')
    if mode=='stock':return data
    new=once(data,group,group.replace(b'gain_control = true',b'gain_control = false'))
    require(digest(new)==FIXED,'unexpected candidate bytes')
    return new
def quiet_copy(member,dest):
    require(not dest.exists() and not dest.is_symlink(),'fresh isolated fixture path required')
    source=member/'scripts'
    for name,pin in HASH.items():
        p=source/name
        require(not p.is_symlink() and digest(p.read_bytes())==pin,'unrecognized original fixture: '+name)
    require(not any(p.is_symlink() for p in source.rglob('*')),'source scripts must not be links')
    shutil.copytree(source,dest/'scripts',ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    path=dest/'scripts'
    def edit(file,pairs):
        p=path/file;s=p.read_text()
        for old,new in pairs:s=once(s,old,new)
        ast.parse(s);p.write_text(s)
    edit('gui_speech_witness.py',[('import math\n','import math\nfrom rh_fixed_input_preflight import quarter\n'),
                                   ('+sample);original.seek(0)','+quarter(sample));original.seek(0)')])
    edit('gui_speech_call.py',[('import time\n','import time\nfrom rh_fixed_input_preflight import start_phase,finish\n'),
                                ("        print('GPUI_SPEECH_ONLY_PHASE '+stage","        start_phase(stage)\n        print('GPUI_SPEECH_ONLY_PHASE '+stage"),
                                ("    if window is not None:print('GPUI_VIRTUAL_SIX_WHOLE_WINDOWS_", "    if window is not None:finish()\n    if window is not None:print('GPUI_VIRTUAL_SIX_WHOLE_WINDOWS_")])
    edit('gui_speech_window.py',[('    return Measurements(now,original)','    from rh_fixed_input_preflight import observe\n    observe(ref,sender,heard,original,now)\n    return Measurements(now,original)')])
    require(not (path/'rh_fixed_input_preflight.py').exists(),'helper collision')
    shutil.copyfile(HERE/'low.py',path/'rh_fixed_input_preflight.py')
def main(mode):
    tmp=Path(os.environ['RUNNER_TEMP']).resolve()
    member=Path.cwd().resolve()
    require(member==Path(os.environ['GITHUB_WORKSPACE']).resolve()/'member' and
            subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()==SOURCE and
            not subprocess.check_output(['git','status','--porcelain']),'frozen ordinary member checkout required')
    stage=tmp/'rh-gain-gui-stage';prov=json.loads((stage/'stage-prov.json').read_text())
    records=[p for p in prov['path_packages'] if (p['name'],p['version'])==('webrtc-sys','0.4.2')]
    require(prov['source_commit']==SOURCE and len(records)==1 and records[0]['patched_files'][REL]==STOCK and
            records[0]['path']=='patched-upstream/webrtc-sys-0.4.2','not the reviewed source bridge')
    root=stage/'source'/records[0]['path'];cpp=root/REL
    before=cpp.read_bytes();after=apply_cpp(before,mode)
    # Check every held path/byte in this dependency before and after the single assignment.
    def inventory():return {p.relative_to(root).as_posix():digest(p.read_bytes()) for p in root.rglob('*') if p.is_file()}
    require(not any(p.is_symlink() for p in root.rglob('*')) and inventory()==records[0]['patched_files'],'unexpected extra source')
    quiet_copy(member,tmp/'rh-quiet-preflight')
    if before!=after:cpp.write_bytes(after)
    require(inventory()==records[0]['patched_files']|{REL:digest(after)},'edited outside the fixed source')
    print('GPUI_FIXED_MEMBER_SOURCE mode='+mode+' cpp_sha256='+digest(after)+' AEC=on NS=on observer=none',flush=True)
if __name__=='__main__':
    require(len(sys.argv)==2,'choose stock or candidate')
    main(sys.argv[1])
