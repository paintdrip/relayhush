"""Apply a read-only source-level witness to a separately labeled, already staged Linux test program only."""
import hashlib,json,os,shutil,subprocess
from pathlib import Path

SOURCE='ed06dad628326dc52f103f8632c08c9608e7f9ea'
PINS={'crates/media/src/sfu.rs':'7d2c06b5e8de29aebc1215cc44b618e003af5fe7e0d50ae6017d7f156895e7a9','scripts/gui_mix_bracket.py':'3771f94ce298d3b227d8d07ffe26ecfd528bf6ab32a4b2e70a2dfeb80cd392ba',
      'scripts/run_native_gui_mix_lab.py':'d68a28a7fd3482faffc1b13cf7d3bb365abe88c8a9c92b7172b1998d5b47801f','scripts/run_isolated_gpui_mix.sh':'d24b83a0cee63af14a209a4f95d3a49069c927e8ce16ad77c799c5b9884d4921'}
HOOK='        Ok(Self {\n            room,\n            audio,\n            state,\n'
def require(v):
    if not v:raise ValueError('fixed disposable source and scope required')
def single(s,old,new):
    require(s.count(old)==1);return s.replace(old,new,1)
def checked(p,k):
    b=p.read_bytes();require(hashlib.sha256(b).hexdigest()==PINS[k]);return b.decode('utf-8')
def arm(s):
    anchor="                bounded_gui_tone(root,'a',envs['a'],processes,400)"
    before="""                if workload=='tones-overlap':
                    for r in ('a','b'):
                        marker=root/r/'enable-private-publisher-witness'
                        with marker.open('xb') as f:f.write(b'1')
"""
    return single(s,anchor,before+anchor)

def transform(member,stage,harness):
    files=Path(__file__).resolve().parent
    require(not harness.exists() and member.is_dir() and stage.is_dir())
    for k in PINS:checked(member/k,k)
    k='crates/media/src/sfu.rs';s=checked(stage/k,k)
    block='#[path="fixture_publisher_observer.rs"]\nmod fixture_publisher_observer;\n\n'
    s=single(s,'use crate::{\n',block+'use crate::{\n')
    s=single(s,HOOK,'        if !diagnostic { fixture_publisher_observer::spawn(Arc::downgrade(&state)); }\n'+HOOK)
    for src,dst in [('publisher.rs','fixture_publisher_observer.rs'),('source_math.rs','fixture_publisher_math.rs')]:
        dest=(stage/k).parent/dst;require(not dest.exists());shutil.copyfile(files/src,dest)
    (stage/k).write_text(s,encoding='utf-8',newline='\n')
    harness.mkdir();shutil.copytree(member/'scripts',harness/'scripts')
    k='scripts/run_native_gui_mix_lab.py';(harness/k).write_text(arm(checked(harness/k,k)),encoding='utf-8',newline='\n')
    k='scripts/gui_mix_bracket.py';s=checked(harness/k,k)
    old='        if not self.overlap:return\n        if (sample'
    new='        if not self.overlap:return\n        from fixture_publisher_report import report\n        report(self.dir,label,sample)\n        if (sample'
    (harness/k).write_text(single(s,old,new),encoding='utf-8',newline='\n')
    shutil.copyfile(files/'report.py',harness/'scripts/fixture_publisher_report.py')

if __name__=='__main__':
    require(os.environ.get('GITHUB_REPOSITORY')=='paintdrip/relayhush' and os.environ.get('GITHUB_REF')=='refs/heads/gpui-device-processing-lab-20261229' and os.environ.get('RUNNER_OS')=='Linux')
    ws=Path(os.environ['GITHUB_WORKSPACE']).resolve();tmp=Path(os.environ['RUNNER_TEMP']).resolve()
    member=ws/'member';stage=tmp/'rh-gain-gui-stage'/'source'
    require(subprocess.check_output(['git','-C',str(member),'rev-parse','HEAD'],text=True).strip()==SOURCE)
    require(not subprocess.check_output(['git','-C',str(member),'status','--porcelain']).strip())
    require(json.loads((stage.parent/'stage-prov.json').read_text())['source_commit']==SOURCE)
    transform(member,stage,tmp/'rh-sender-witness-harness')
    print('PRIVATE_PUBLISHER_READ_ONLY_OVERLAY no_candidate_or_distributable_program')
