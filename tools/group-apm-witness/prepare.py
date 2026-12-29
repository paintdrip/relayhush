"""One disposable, source-hash-checked Linux test overlay, never a package path."""
import ast, hashlib, json, os, shutil, subprocess
from pathlib import Path
SOURCE = '520fd3b2918e21ed5fa0a29bba8714acc965f462'
PIN = {'gui_mix_bracket.py':'3771f94ce298d3b227d8d07ffe26ecfd528bf6ab32a4b2e70a2dfeb80cd392ba',
       'run_native_gui_mix_lab.py':'d68a28a7fd3482faffc1b13cf7d3bb365abe88c8a9c92b7172b1998d5b47801f',
       'run_isolated_gpui_mix.sh':'d24b83a0cee63af14a209a4f95d3a49069c927e8ce16ad77c799c5b9884d4921',
       'prepare_participant_gain_source.py':'fb6aa3bcd7cc6bd8ed821926c3437018677d3ec983e3bfc721feef7d85533fbf'}
REL = 'src/peer_connection_factory.cpp'
CPP = '53a1ad05d02ca78d4d79a4029d9d5a629745a71495bf210f71780874764d48cd'  # AFTER the normal gain bridge
FILES = Path(__file__).resolve().parent
def check(value,why):
    if not value:raise ValueError(why)
def digest(p):
    check(p.is_file() and not p.is_symlink(),'regular source required')
    return hashlib.sha256(p.read_bytes()).hexdigest()
def once(s,was,new):
    check(s.count(was)==1,'manifest anchor mismatch')
    return s.replace(was,new,1)
def transform(member,stage,harness):
    check(not harness.exists() and not harness.is_symlink(),'fresh private harness required')
    for f,h in PIN.items():check(digest(member/'scripts'/f)==h,'unknown source harness')
    prov=json.loads((stage/'stage-prov.json').read_text())
    check(prov['source_commit']==SOURCE,'source commit mismatch')
    pk=[x for x in prov['path_packages'] if (x['name'],x['version'])==('webrtc-sys','0.4.2')]
    check(len(pk)==1 and pk[0]['patched_files'][REL]==CPP,'normal gain provenance required')
    cpp=stage/'source'/'patched-upstream'/'webrtc-sys-0.4.2'/REL
    check(digest(cpp)==CPP,'reviewed receiver-gain bridge must already be present')
    includes={'rh_fixture_band.h':'band.h','rh_fixture_post_apm.h':'probe.h'}
    for inc in includes:check(not (cpp.parent/inc).exists() and not (cpp.parent/inc).is_symlink(),'fresh header required')
    new=once(cpp.read_text(),'#include "livekit/peer_connection_factory.h"','#include "livekit/peer_connection_factory.h"\n#include "rh_fixture_post_apm.h"')
    new=once(new,'  dependencies.audio_processing_builder = std::make_unique<webrtc::BuiltinAudioProcessingBuilder>();','  dependencies.audio_processing_builder = rh_diag::builder();')
    s=(member/'scripts'/'run_native_gui_mix_lab.py').read_text()
    needle="                bounded_gui_tone(root,'a',envs['a'],processes,400)"
    s=once(s,needle,"""                if workload=='tones-overlap':
                    for r in ('a','b'):
                        if envs[r]['PULSE_SERVER']!='unix:'+str(root/r/'pulse.sock') or envs[r]['XDG_RUNTIME_DIR']!=str(root/r):
                            raise LabError('FAIL_PRIVATE_SYNTHETIC_PROBE_ONLY')
                        with (root/r/'allow-only-synthetic-post-apm').open('xb') as flag:
                            flag.write(b'1')
"""+needle)
    b=(member/'scripts'/'gui_mix_bracket.py').read_text()
    b=once(b,';st[tag]=True',';st[tag]=True;st[tag+"-ms"]=time.monotonic_ns()//1000000')
    marker="            with suppress(OSError):path('end').write_bytes(b'1')"
    b=once(b,marker,marker+"""
            if self.overlap and 'core-start-ms' in st and 'core-stop-ms' in st:
                from fixture_post_apm import snapshot
                st['post_apm']=snapshot(self.dir, st['core-start-ms'], st['core-stop-ms'])""")
    marker='    def decoded_report(self,label,sample):\n        if not self.overlap:return'
    b=once(b,marker,marker+"""
        from fixture_post_apm import report
        report(label,(sample or {}).get('post_apm',{}))""")
    ast.parse(s);ast.parse(b)
    shutil.copytree(member/'scripts',harness/'scripts',ignore=shutil.ignore_patterns('__pycache__'))
    dest=harness/'scripts'
    (dest/'run_native_gui_mix_lab.py').write_text(s);(dest/'gui_mix_bracket.py').write_text(b)
    shutil.copyfile(FILES/'report.py',dest/'fixture_post_apm.py')
    for inc,p in includes.items():shutil.copyfile(FILES/p,cpp.parent/inc)
    cpp.write_text(new)

if __name__=='__main__':
    m=Path.cwd();ws=Path(os.environ['GITHUB_WORKSPACE']);tmp=Path(os.environ['RUNNER_TEMP'])
    check(m==ws/'member' and subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()==SOURCE and
          not subprocess.check_output(['git','status','--porcelain']),'unchanged fixed checkout required')
    transform(m,tmp/'rh-gain-gui-stage',tmp/'rh-private-apm-harness')
    print('GPUI_POST_APM_PREPARED exact member sources plus isolated observer; binary not distributable')
