"""Known synthetic near/far input only; independently align the original reverse frames, never fake microphone callbacks."""
from pathlib import Path
import hashlib,importlib.util,subprocess,sys
HERE=Path(__file__).resolve().parent
def checked(path,sha):
    if path.resolve()!=path or not path.is_file() or path.is_symlink() or hashlib.sha256(path.read_bytes()).hexdigest()!=sha:
        raise ValueError('unknown source')
    return path
def module():
    f=checked(HERE.parent/'apm-reverb-control/compare.py','41355137d601af60bbcd4c4ffeb0512a0944e68bcc4de15758250c43e3e04d97')
    spec=importlib.util.spec_from_file_location('fixed_synthetic_multipath',f);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
def derive():
    base=module();m=base.parent();roots=m.pinned_sources();one=m.once
    c,py=base.derive()
    c=one(c,'#include <algorithm>','#include "reference.h"\n#include <algorithm>')
    c=one(c,'shape>10','shape>13')
    c=one(c,'(policy!=0&&(policy<11||policy>14))','(policy!=0&&policy!=9&&(policy<15||policy>17))')
    a=c.index(' if(policy>=11) {');b=c.index(' auto p=builder.Build(env);',a)
    if a>=b or 'ec.ep_strength.default_len' not in c[a:b]:raise ValueError('unknown comparison policies')
    c=c[:a]+c[b:]
    c=one(c,'cfg.echo_canceller.enabled=policy!=2;','cfg.echo_canceller.enabled=policy==0||policy==17;')
    c=one(c,'actual.echo_canceller.enabled!=(policy!=2)','actual.echo_canceller.enabled!=(policy==0||policy==17)')
    c=one(c,'webrtc::StreamConfig format(48000,1);','''const int report=shape==11?20:shape==12?100:60;
 Alternative alt;if(!alt.open(policy,report))return -12;
 webrtc::StreamConfig format(48000,1);''')
    c=one(c,'    delay[k%6][j]=far[j];continue;','''    if(shape>=11){
     far[j]=sample(6500*filtered+fword);
     const int lag=shape==13&&k>=at?9:6;
     in[j]=sample(.35*long_echo[(k+19-lag)%19][j]);long_echo[k%19][j]=far[j];
    }
    delay[k%6][j]=far[j];continue;''')
    c=one(c,'if((shape==7||shape==10)&&k>=at-150&&k<at)continue;','if((shape==7||shape>=10)&&k>=at-150&&k<at)continue;')
    c=one(c,'if(((shape==7||shape==10)?','if(((shape==7||shape>=10)?')
    c=one(c,'if(p->ProcessReverseStream(far.data()', 'alt.render(far.data());\n  if(p->ProcessReverseStream(far.data()')
    c=one(c,'p->set_stream_delay_ms(60)||p->ProcessStream(in.data()','p->set_stream_delay_ms(report)||p->ProcessStream(alt.capture(in.data(),far.data())')
    h=checked(HERE.parent/'apm-speech-alternatives/reference.h','90c4501040610391b35c1f1604323059da1cee726a1c993831c95c1c9a75c601').read_text()
    h=one(h,'#pragma once','#pragma once\n#include "time_align.h"')
    h=one(h,'bool simultaneous_ = false;','rh_timing::History history_;unsigned alignment_=0;bool simultaneous_ = false;')
    h=one(h,'bool open(int policy) {','''bool open(int policy,int report) {
    if(report<0 || report>=180)return false;
    alignment_=policy==15||policy==17?unsigned(std::max(report-30,0)):policy==16?unsigned(report):0u;''')
    h=one(h,'if (policy == 7 || policy == 9) {','if (policy == 7 || policy == 9 || policy>=15) {')
    h=one(h,'if (echo_ && !simultaneous_) speex_echo_playback(echo_.get(), far);','if(echo_){history_.advance(far);if(!simultaneous_)speex_echo_playback(echo_.get(),far);}')
    h=one(h,'if (simultaneous_) speex_echo_cancellation(echo_.get(), near, far, cleaned_.data());','if (simultaneous_) speex_echo_cancellation(echo_.get(), near, history_.at(alignment_), cleaned_.data());')
    py=one(py,'(0,11,12,13,14)','(0,9,15,16,17)')
    py=one(py,'{4,7,8,9,10}','{4,7,8,9,10,11,12,13}')
    py=one(py,'(1,2,3,4,7,8,9,10)','(1,2,3,4,7,8,9,10,11,12,13)')
    py=one(py,'for shape in range(11):','for shape in range(14):')
    py=one(py,"'-I'+str(inc),","'-I'+str(inc),'-I'+str(HERE.parents[1]/'speexdsp-1.2.1/include'),")
    py=one(py,"str(sdk/'lib/libwebrtc.a'),", "str(sdk/'lib/libwebrtc.a'),str(HERE.parents[1]/'speexdsp-1.2.1/libspeexdsp/.libs/libspeexdsp.a'),")
    return c,py,h
def main(sdk,clang,sdk_zip,xiph,work):
    m=module().parent();roots=m.pinned_sources();c,py,h=derive()
    m.safe_work(work);m.build_speex(xiph,work)
    causal=work/'known-impulses'
    subprocess.run(['c++','-std=c++20','-Wall','-Wextra','-Werror',str(HERE/'check.cc'),'-o',str(causal)],check=True)
    subprocess.run([str(causal)],check=True)
    for name,p in roots.items():
        dest=work/name;dest.parent.mkdir(parents=True,exist_ok=True);dest.write_bytes(p.read_bytes())
    folder=work/'tools/apm-speech-transfer'
    (folder/'check.cc').write_text(c);(folder/'run.py').write_text(py);(folder/'reference.h').write_text(h)
    (folder/'time_align.h').write_bytes((HERE/'time_align.h').read_bytes())
    subprocess.run([sys.executable,'-B',str(folder/'run.py'),str(sdk),str(clang),str(work/'private-elf'),str(sdk_zip)],check=True)
if __name__=='__main__':
    if len(sys.argv)!=6:raise SystemExit('usage: run.py SDK_DIR CLANG_DIR SDK_ZIP SPEEXDSP_SOURCE_TGZ FRESH_PRIVATE_DIR')
    main(*(Path(x).absolute() for x in sys.argv[1:]))
