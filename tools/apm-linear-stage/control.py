"""Differentiate linear AEC residual from the final processed sample. No OS audio or packet path."""
import hashlib,importlib.util,sys
from pathlib import Path
H=Path(__file__).resolve().parent
BASE=H.parent/'apm-window-control'
PINS={'check.cc':'024db31421e5097482df3e43faa49a19e418152a6701180203e2c59fe2d7ba6e','meter.h':'9bb6115da59521f5f52958751b14143a409924316acbf23f369dde1ac7cba69c','run.py':'5a09a3bad92a64d0bea4455e67ebcb7c67eedf68a10bea89790eb8b05fdf4967'}
def once(s,a,b):
    if s.count(a)!=1:raise ValueError('unknown source control')
    return s.replace(a,b)
def compose():
    if any((BASE/n).is_symlink() or hashlib.sha256((BASE/n).read_bytes()).hexdigest()!=v for n,v in PINS.items()):raise ValueError('not the original comparator')
    s=(BASE/'check.cc').read_text()
    s=once(s,'struct Run {','''struct LinearMeter {
  unsigned hz,frames=0;
  double x=0,y=0;
  explicit LinearMeter(unsigned f):hz(f){}
  bool add(const std::array<float,160>& a,double& magnitude) {
    for(unsigned i=0;i<160;i++) {
      const auto v=double(a[i])*32768.;require(std::isfinite(v)&&std::abs(v)<=32769.,"LINEAR_UNIT_RANGE");
      const auto t=2*pi*hz*(160*frames+i)/16000.;
      x+=v*std::cos(t);y+=v*std::sin(t);
    }
    if(++frames!=10)return false;
    magnitude=std::hypot(x,y)*2./1600.;frames=0;x=y=0;return true;
  }
};
struct Run {
  bool watch;LinearMeter residual;std::vector<int16_t> exact;''')
    # Both sides of the official upstream audioproc_float setup are required.
    s=once(s,'struct Run {\n  bool watch;', '''webrtc::scoped_refptr<A> build_stage(const webrtc::Environment& e,bool watch) {
  webrtc::BuiltinAudioProcessingBuilder builder;
  if(watch) {
    webrtc::EchoCanceller3Config ec;ec.filter.export_linear_aec_output=true;
    require(webrtc::EchoCanceller3Config::Validate(&ec),"VALID_AEC_CONFIGURATION");
    builder.SetEchoCancellerConfig(ec,std::nullopt); // mono fixture, upstream audioproc_float
  }
  return builder.Build(e);
}
struct Run {
  bool watch;''')
    s=once(s,'p(webrtc::BuiltinAudioProcessingBuilder().Build(e))','p(build_stage(e,enabled))')
    s=once(s,'bool agc,int ref,bool drop)','bool agc,int ref,bool drop,bool enabled)')
    s=once(s,':members(group),hz(f)',':watch(enabled),residual(f),members(group),hz(f)')
    s=once(s,'cfg.echo_canceller.enabled=true;','cfg.echo_canceller.enabled=true;cfg.echo_canceller.export_linear_aec_output=watch;')
    s=once(s,'require(c.echo_canceller.enabled&&c.noise_suppression.enabled','require(c.echo_canceller.export_linear_aec_output==watch&&!c.noise_suppression.analyze_linear_aec_output_when_available&&c.echo_canceller.enabled&&c.noise_suppression.enabled')
    s=once(s,'outbands,srcbands;','outbands,srcbands,linear;')
    s=once(s,'      if(measure&&step>=blocks-100){','''      exact.insert(exact.end(),out.begin(),out.end());
      if(measure&&step>=blocks-100){
        if(watch) {
          std::array<std::array<float,160>,1> chunk{};
          require(p->GetLinearAecOutput(chunk),"LIVE_LINEAR_EXPORT");
          double level=0;if(residual.add(chunk[0],level))linear.push_back(level);
        }''')
    s=once(s,'    double lo=*std::min_element(outbands.begin(),outbands.end())/baseline,','''    if(!watch)return;
    require(linear.size()==10,"TEN_LINEAR_WINDOWS");
    const auto at=unsigned(std::min_element(outbands.begin(),outbands.end())-outbands.begin());
    std::printf("APM_STAGES n=%d hz=%u adaptive=%d ref=%d reverse_when_empty=%d stage=%s worst=%u original_ratio=%.4f input=%.1f linear=%.1f final=%.1f med_input=%.1f med_linear=%.1f med_final=%.1f\\n",members,hz,adaptive,reference,!drop_reverse,label,at,outbands[at]/baseline,srcbands[at],linear[at],outbands[at],measure::median(srcbands),measure::median(linear),measure::median(outbands));
    double lo=*std::min_element(outbands.begin(),outbands.end())/baseline,''')
    s=once(s,'Run(env,n,f,agc,ref,drop).go();','''Run plain(env,n,f,agc,ref,drop,false);plain.go();
      Run inspect(env,n,f,agc,ref,drop,true);inspect.go();
      require(plain.exact.size()==inspect.exact.size()&&!plain.exact.empty(),"PAIR_SIZE");
      auto unequal=std::inner_product(plain.exact.begin(),plain.exact.end(),inspect.exact.begin(),size_t(0),std::plus<>(),std::not_equal_to<>());
      std::printf("APM_STAGES_EXPORT_PARITY members=%d hz=%u adaptive=%d ref=%d reverse_when_empty=%d samples=%zu changed=%zu\\n",n,f,agc,ref,!drop,plain.exact.size(),unequal);
      require(unequal==0,"EXPORT_CHANGED_FINAL_AUDIO");''')
    s=once(s,'#include <cstdlib>','#include <cstdlib>\n#include <numeric>\n#include <functional>')
    return s
def main(sdk,clang,scratch,archive):
    scratch.mkdir(mode=0o700,parents=False,exist_ok=False)
    (scratch/'check.cc').write_text(compose());(scratch/'meter.h').write_bytes((BASE/'meter.h').read_bytes())
    spec=importlib.util.spec_from_file_location('vetted_original_sdk',BASE/'run.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);mod.src=scratch
    mod.run(sdk,clang,scratch/'private-control',archive)
if __name__=='__main__':main(*(Path(x).resolve() for x in sys.argv[1:]))
