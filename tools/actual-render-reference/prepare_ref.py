"""Private numeric-only observer in one exact ephemeral bridge; never used by packaging."""
import ast,hashlib,importlib.util,json,mmap,os,shutil,subprocess,sys
from pathlib import Path
HERE=Path(__file__).resolve().parent
def module(path):
    sp=importlib.util.spec_from_file_location('reference_scope_base',path);m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m);return m
base=module(HERE.parent/'group-apm-witness/prepare.py')
SOURCE='8e50d2e7a3298fba59df596c99daec7876436a36'
base.SOURCE=SOURCE;base.PIN=base.PIN|{'run_native_gui_mix_lab.py':'c0334bea3bba17c9c1e7e01d22f4e0563171654b9b78978a52528590e2c878da','run_isolated_gpui_mix.sh':'ac3d0727af199380a56d4bfbd891b750b0fc83991d6a5fa0bd0c70b7edc4ef82'}
check=base.check;digest=base.digest;once=base.once
BRIDGE='source/patched-upstream/webrtc-sys-0.4.2';H='src/rh_fixture_render_reference.h'
POST={'src/peer_connection_factory.cpp': 'efc84e4280b312f9392b814b8259d8252210947569d2a1a02f9d24151c21c3d8', 'src/rh_fixture_band.h': '0fd5cafcafc5a8390baac8fdafedd1d7e59af25455f63579c5fb3fafb59cc216', 'src/rh_fixture_post_apm.h': 'f88157fc9b18f19d6bfe88452b9acb4bc304816d8104266ef216d65e85126ece', 'src/rh_fixture_render_reference.h': '6a19cf50795f364631c35dc14ee77d1903f60415c3edce82ee4fefae8453551e'}
FIXTURE={'run_native_gui_mix_lab.py': 'ef25d5e00a6fa84d51c2f4846c8c53f8df84e65cc260b1ce212cf519ab8763d0', 'gui_mix_bracket.py': 'ccbcd3f169f75b4a99b7e34359875575e10dc5ed215225f771763fb823ba8ad3', 'fixture_post_apm.py': '204a14a7473458a51fa0da64c041e740eeec22f5d563d7f2f833c96d47f369b1'}
def files(root):
    check(not any(f.is_symlink() for f in root.rglob('*')),'symbolic input')
    return {p.relative_to(root).as_posix():digest(p) for p in root.rglob('*') if p.is_file()}
def candidate():
    m=Path.cwd();ws=Path(os.environ['GITHUB_WORKSPACE']).resolve();tmp=Path(os.environ['RUNNER_TEMP']).resolve()
    check(m==ws/'member' and subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()==SOURCE and not subprocess.check_output(['git','status','--porcelain']),'fixed untouched ordinary member checkout')
    return m,tmp/'rh-gain-gui-stage',tmp/'rh-observed-member'
def assemble(member,stage,dest):
    recs=json.loads((stage/'stage-prov.json').read_text())
    check(recs['source_commit']==SOURCE,'wrong exact checkout');rows=recs['path_packages']
    check({(p['name'],p['version']) for p in rows}=={('webrtc-sys','0.4.2'),('libwebrtc','0.5.2')} and len(rows)==2,'unexpected native roots')
    for p in rows:
        loc=stage/'source/patched-upstream'/(p['name']+'-'+p['version'])
        check(files(loc)==p['patched_files'],'initial native source provenance mismatch')
    known=next(p['patched_files'] for p in rows if p['name']=='webrtc-sys')
    base.transform(member,stage,dest)
    loc=stage/BRIDGE;cpp=loc/base.REL
    check(not (loc/H).exists() and not (loc/H).is_symlink(),'fresh observer header')
    shutil.copyfile(HERE/'reference.h',loc/H)
    orig=cpp.read_text();s=once(orig,'#include "rh_fixture_post_apm.h"','#include "rh_fixture_render_reference.h"')
    s=once(s,'dependencies.audio_processing_builder = rh_diag::builder();','dependencies.audio_processing_builder = rh_reference::builder();')
    check('RH_REFERENCE_MEMORY_SELF_CHECK' not in s and s.count('  audio_options.echo_cancellation = true;\n  audio_options.auto_gain_control = true;\n  audio_options.noise_suppression = true;')==1,'stock audio required')
    cpp.write_text(s)
    ef={x:digest(loc/x) for x in (base.REL,'src/rh_fixture_band.h','src/rh_fixture_post_apm.h',H)}
    check(files(loc)==known|ef,'unexpected additional native source change')
    scripts=dest/'scripts';shutil.copyfile(HERE/'report.py',scripts/'fixture_post_apm.py')
    p=scripts/'run_native_gui_mix_lab.py';s=p.read_text()
    s=once(s,'        baseline_bracket=observer.latest if observer else None',"""        baseline_bracket=observer.latest if observer else None
        if observer and observer.overlap:
            from fixture_post_apm import report as render_reference_report
            render_reference_report('BASELINE',(observer.latest or {}).get('post_apm',{}))""")
    s=once(s,'            def limits(value):',"""            if observer and observer.overlap:
                from fixture_post_apm import report as render_reference_report
                render_reference_report(name,(observer.latest or {}).get('post_apm',{}))
            def limits(value):""")
    ast.parse(s);p.write_text(s)
    mods={n:digest(scripts/n) for n in ('run_native_gui_mix_lab.py','gui_mix_bracket.py','fixture_post_apm.py')}
    # No verifier or callback shell command is permitted to change. Ignore only stock pycache.
    graph={p.relative_to(member/'scripts').as_posix():digest(p) for p in (member/'scripts').rglob('*') if p.is_file() and '__pycache__' not in p.parts}
    check(files(scripts)==graph|mods,'unexpected harness change')
    return ef,mods
def binary(action,tmp,stage,dest):
    check(action in ('hold','verify'),'unknown action')
    check(all(digest(stage/BRIDGE/n)==h for n,h in POST.items()) and all(digest(dest/'scripts'/n)==h for n,h in FIXTURE.items()),'observer source changed')
    sys.path.insert(0,str(Path.cwd()/'scripts'));from run_native_gui_mix_lab import exact_binary
    held={}
    for prefix,name in [('desktop','relayhush-desktop'),('control','relayhush-server')]:
        p=exact_binary(tmp/('relayhush-'+prefix+'-build.jsonl'),name)
        check(not p.is_symlink() and 1024*1024<p.stat().st_size<256*1024*1024,'unexpected development file')
        with p.open('rb') as f:
            if prefix=='desktop':
                with mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as data:
                    check(all(data.find(x)>=0 for x in (b'render-ref-',b'allow-only-synthetic-post-apm')),'native observer not present in member')
            held[name]=[hashlib.file_digest(f,'sha256').hexdigest(),p.stat().st_size]
    token=json.dumps(held,sort_keys=True);save=tmp/'rh-native-ref-held.json'
    if action=='hold':
        with save.open('x') as out:out.write(token)
        print('GPUI_RENDER_REF_HELD_ELF '+token+' no_export',flush=True)
    else:check(save.read_text()==token,'real member or server changed')
if __name__=='__main__':
    check(len(sys.argv)==2 and len(POST)==4 and len(FIXTURE)==3,'approved complete observer recipe required')
    member,stage,dest=candidate()
    if sys.argv[1]=='prepare':
        check(assemble(member,stage,dest)==(POST,FIXTURE),'observer derivation mismatch')
        print('GPUI_RENDER_REF_SOURCE '+json.dumps(POST,sort_keys=True)+' ordinary_stock_options_unmodified',flush=True)
    else:binary(sys.argv[1],stage.parent,stage,dest)
