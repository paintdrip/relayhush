"""One exact real candidate. Build four independent algorithms only inside A's owned synthetic fixture."""
import ast,hashlib,importlib.util,json,mmap,os,shutil,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
P=HERE.parent/'actual-render-reference/prepare_ref.py'
if hashlib.sha256(P.read_bytes()).hexdigest()!='5873b1aa55efcd23555416e5f26be48f4136cf620fd34f83e3a2de8368a60995':raise ValueError('unknown first beacon stage')
s=importlib.util.spec_from_file_location('prior_observation_only',P);ref=importlib.util.module_from_spec(s);s.loader.exec_module(ref)
check,once,digest=ref.check,ref.once,ref.digest
SOURCE='318bbcea42700335d0af409ac40f23a140463472';ref.SOURCE=ref.base.SOURCE=SOURCE
HEADER='src/rh_fixture_same_input.h'
CHANGES={'src/rh_fixture_band.h': '0fd5cafcafc5a8390baac8fdafedd1d7e59af25455f63579c5fb3fafb59cc216', 'src/rh_fixture_render_reference.h': '6a19cf50795f364631c35dc14ee77d1903f60415c3edce82ee4fefae8453551e', 'src/rh_fixture_post_apm.h': 'f88157fc9b18f19d6bfe88452b9acb4bc304816d8104266ef216d65e85126ece', 'src/rh_fixture_same_input.h': 'f76ad36c05e544e6f654f16ea6a6201212e6592469c2243cfc9e0f5a162916bc', 'src/peer_connection_factory.cpp': '4d38db096b2813e1caf8229f8736c96bba296e0a804e8028879c27008b2c89c5'}
FIX={'run_native_gui_mix_lab.py': 'cf31967e177e38708cdc0e7f28059bdf1cdee537423aaa895df68cb68f0d60b2', 'gui_mix_bracket.py': 'ccbcd3f169f75b4a99b7e34359875575e10dc5ed215225f771763fb823ba8ad3', 'fixture_post_apm.py': '27c7518e1b0ad611d132743a18b0453419ae3706e7862db0fea4241810a09d30'}
def compose(m,stage,dest):
 check(ref.assemble(m,stage,dest)==(ref.POST,ref.FIXTURE),'exact preceding verified derivation required')
 loc=stage/ref.BRIDGE;scripts=dest/'scripts';cpp=loc/ref.base.REL
 check(not (loc/HEADER).exists() and not (loc/HEADER).is_symlink(),'fresh shadow header')
 shutil.copyfile(HERE/'shadow.h',loc/HEADER)
 ss=cpp.read_text();ss=once(ss,'#include "rh_fixture_render_reference.h"','#include "rh_fixture_same_input.h"');ss=once(ss,'dependencies.audio_processing_builder = rh_reference::builder();','dependencies.audio_processing_builder = rh_same::builder();')
 check('RH_SHADOW_MEMORY_CHECK' not in ss and 'audio_options.echo_cancellation = true;\n  audio_options.auto_gain_control = true;\n  audio_options.noise_suppression = true;' in ss,'ordinary source must remain unchanged');cpp.write_text(ss)
 cover={k:digest(loc/k) for k in set(ref.POST)|{HEADER}}
 prov=json.loads((stage/'stage-prov.json').read_text());known=next(p['patched_files'] for p in prov['path_packages'] if p['name']=='webrtc-sys')
 check(ref.files(loc)==known|cover,'unaccounted file')
 p=scripts/'run_native_gui_mix_lab.py';ss=p.read_text();ss=once(ss,"if workload=='tones-overlap':\n                    for r in ('a','b'):","if workload=='tones-overlap':\n                    for r in ('a',):");ast.parse(ss);p.write_text(ss)
 shutil.copyfile(HERE/'reader.py',scripts/'fixture_post_apm.py')
 fx={k:digest(scripts/k) for k in ref.FIXTURE}
 initial={p.relative_to(m/'scripts').as_posix():digest(p) for p in (m/'scripts').rglob('*') if p.is_file() and '__pycache__' not in p.parts}
 check(ref.files(scripts)==initial|fx,'unexpected verifier change');return cover,fx
def binary(when,tmp,stage,dest):
 check(when in ('hold','verify'),'unknown operation')
 check(all(digest(stage/ref.BRIDGE/k)==v for k,v in CHANGES.items()) and all(digest(dest/'scripts'/k)==v for k,v in FIX.items()),'observer source changed')
 sys.path.insert(0,str(Path.cwd()/'scripts'));from run_native_gui_mix_lab import exact_binary
 known={}
 for prefix,name in [('desktop','relayhush-desktop'),('control','relayhush-server')]:
  p=exact_binary(tmp/('relayhush-'+prefix+'-build.jsonl'),name);check(not p.is_symlink() and 1024*1024<p.stat().st_size<256*1024*1024,'unexpected build product')
  with p.open('rb') as f:
   if prefix=='desktop':
    with mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as data:
     check(all(data.find(x)>=0 for x in (b'zero-decay-apm-',b'allow-only-synthetic-post-apm')),'shadow not linked to real executable')
   known[name]=[hashlib.file_digest(f,'sha256').hexdigest(),p.stat().st_size]
 txt=json.dumps(known,sort_keys=True);save=tmp/'rh-held-same-input.json'
 if when=='hold':
  with save.open('x') as out:out.write(txt)
  print('GPUI_SAME_INPUT_HELD_ELF '+txt+' stock_output_only',flush=True)
 else:check(save.read_text()==txt,'member or server bytes changed')
if __name__=='__main__':
 check(len(sys.argv)==2 and len(CHANGES)==5 and len(FIX)==3,'complete reviewed recipe required')
 m,stage,dest=ref.candidate()
 if sys.argv[1]=='prepare':
  check(compose(m,stage,dest)==(CHANGES,FIX),'unknown derived source')
  print('GPUI_SAME_INPUT_SOURCE '+json.dumps(CHANGES,sort_keys=True)+' actual_audio_unchanged',flush=True)
 else:binary(sys.argv[1],stage.parent,stage,dest)
