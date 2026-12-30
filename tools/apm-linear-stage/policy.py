"""Known synthetic references only. Compare the one official linear-analysis NS setting without changing the app."""
import importlib.util,sys
from pathlib import Path
from control import BASE,compose,once
def main(sdk,clang,scratch,archive):
    source=compose()
    source=once(source,'cfg.noise_suppression.enabled=true;','cfg.noise_suppression.enabled=true;cfg.noise_suppression.analyze_linear_aec_output_when_available=watch;')
    source=once(source,'&&!c.noise_suppression.analyze_linear_aec_output_when_available&&','&&c.noise_suppression.analyze_linear_aec_output_when_available==watch&&')
    source=once(source,'require(unequal==0,"EXPORT_CHANGED_FINAL_AUDIO");','/* This one analysis option intentionally differs; never used by a member. */')
    scratch.mkdir(mode=0o700,parents=False,exist_ok=False);(scratch/'check.cc').write_text(source);(scratch/'meter.h').write_bytes((BASE/'meter.h').read_bytes())
    spec=importlib.util.spec_from_file_location('paired_official_sdk',BASE/'run.py');mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);mod.src=scratch
    mod.run(sdk,clang,scratch/'private-control',archive)
if __name__=='__main__':main(*(Path(x).resolve() for x in sys.argv[1:]))
