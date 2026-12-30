"""Off-device, source-pinned, fixed stimuli only. No user audio, network access or file output except in the private work directory."""
import hashlib
import importlib.util
from pathlib import Path
import subprocess
import sys

HERE=Path(__file__).resolve().parent
REPO=HERE.parents[1]
def checked(p, expected):
    if not p.is_file() or p.is_symlink() or p.resolve()!=p or hashlib.sha256(p.read_bytes()).hexdigest()!=expected:
        raise ValueError('unrecognized source input')
    return p

def once(s,old,new):
    if s.count(old)!=1: raise ValueError('unrecognized derivation anchor')
    return s.replace(old,new)

def skip_late_addition(material):
    # This leaves UpdateReverb, the ERL state, and direct/linear and nonlinear estimates running.
    for n in (6,8):
        ind=' '*n
        old='\n'+ind+'AddReverb(R2);\n'+ind+'AddReverb(R2_unbounded);'
        material=once(material,old,'\n'+ind+'/* fixed offline comparison: omit late power addition */')
    return material

def parent():
    p=checked(HERE.parent/'apm-speech-alternatives/compare.py','c3132eab9f80a702453952a505d155d1b9e3df973c6ef629bf53025d70083ce0')
    sp=importlib.util.spec_from_file_location('earlier_controls',p);m=importlib.util.module_from_spec(sp);sp.loader.exec_module(m);return m

def derive():
    roots=parent().pinned_sources()
    c=roots['tools/apm-speech-transfer/check.cc'].read_text()
    c=once(c,'shape>8','shape>10')
    c=once(c,'policy>4','(policy!=0&&(policy<11||policy>14))')
    c=once(c,'if(policy>=3) {','if(policy>=11) {')
    c=once(c,'if(policy==3)ec.echo_audibility.use_stationarity_properties=true;',
             'if(policy==11||policy==13)ec.ep_strength.default_len=-std::abs(ec.ep_strength.default_len);')
    c=once(c,'if(policy==4)ec.suppressor.dominant_nearend_detection.use_unbounded_echo_spectrum=false;',
             'if(policy==12||policy==13)ec.ep_strength.use_conservative_tail_frequency_response=false;\n  if(policy==14){ec.ep_strength.default_len=0.f;ec.ep_strength.nearend_len=0.f;}')
    c=once(c,'std::array<F,6> delay{};','std::array<F,6> delay{};std::array<F,19> long_echo{};')
    c=once(c,'    delay[k%6][j]=far[j];continue;','''    if(shape==9||shape==10){
     far[j]=sample(6500*filtered+fword);
     const auto old=[&](int ago){return double(long_echo[(k+19-ago)%19][j]);};
     in[j]=sample(.30*old(3)-.14*old(6)+.085*old(11)+.045*old(18));long_echo[k%19][j]=far[j];
    }
    delay[k%6][j]=far[j];continue;''')
    c=once(c,'if(shape==7&&k>=at-150&&k<at)continue;', 'if((shape==7||shape==10)&&k>=at-150&&k<at)continue;')
    c=once(c,'if((shape==7?','if(((shape==7||shape==10)?')
    py=roots['tools/apm-speech-transfer/run.py'].read_text()
    py=once(py,'(0,1,2,3,4)','(0,11,12,13,14)')
    py=once(py,'ECHO = {4,7,8}','ECHO = {4,7,8,9,10}')
    py=once(py,'(1,2,3,4,7,8)','(1,2,3,4,7,8,9,10)')
    py=once(py,'for shape in range(9):','for shape in range(11):')
    return c,py

def main(sdk,clang,sdk_zip,work):
    m=parent();roots=m.pinned_sources();c,py=derive()
    m.safe_work(work)
    for name,p in roots.items():
        dest=work/name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(p.read_bytes())
    folder=work/'tools/apm-speech-transfer'
    (folder/'check.cc').write_text(c);(folder/'run.py').write_text(py)
    subprocess.run([sys.executable,'-B',str(folder/'run.py'),str(sdk),str(clang),str(work/'private-elf'),str(sdk_zip)],check=True)

if __name__=='__main__':
    if len(sys.argv)!=5:raise SystemExit('usage: compare.py SDK_DIR CLANG_DIR SDK_ZIP NEW_PRIVATE_DIR')
    main(*(Path(x).absolute() for x in sys.argv[1:]))
