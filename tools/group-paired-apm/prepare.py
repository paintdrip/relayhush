"""One checked real-source stage, three predetermined no-uplink fixture rooms."""
import ast,importlib.util,os,shutil,subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent
OLD=HERE.parent/'group-apm-witness'
spec=importlib.util.spec_from_file_location('paired_stage_baseline',OLD/'prepare.py')
base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
def transform(member,stage,root):
    variants={k:root/f'rh-paired-apm-{k}' for k in ('stock','aec-off','ns-off')}
    for dest in variants.values():base.check(not dest.exists() and not dest.is_symlink(),'fresh harness required')
    source=variants['stock']
    base.transform(member,stage,source)
    cpp=stage/'source'/'patched-upstream'/'webrtc-sys-0.4.2'/base.REL
    target=cpp.parent/'rh_fixture_pair.h';base.check(not target.exists() and not target.is_symlink(),'fresh fixture header')
    shutil.copyfile(HERE/'paired.h',target)
    s=cpp.read_text();s=base.once(s,'#include "rh_fixture_post_apm.h"','#include "rh_fixture_pair.h"')
    s=base.once(s,'dependencies.audio_processing_builder = rh_diag::builder();','dependencies.audio_processing_builder = rh_pair::builder();')
    s=base.once(s,'  audio_options.echo_cancellation = true;\n  audio_options.auto_gain_control = true;\n  audio_options.noise_suppression = true;',
                """  const char fixture_case = rh_pair::mode();
  audio_options.echo_cancellation = fixture_case != 'A';
  audio_options.auto_gain_control = true;
  audio_options.noise_suppression = fixture_case != 'N';""")
    cpp.write_text(s)
    scripts=source/'scripts';shutil.copyfile(OLD/'report.py',scripts/'pair_counts_core.py')
    shutil.copyfile(HERE/'pair_report.py',scripts/'fixture_post_apm.py')
    p=scripts/'run_native_gui_mix_lab.py';s=p.read_text()
    old="                        with (root/r/'allow-only-synthetic-post-apm').open('xb') as flag:\n                            flag.write(b'1')"
    s=base.once(s,old,old+"\n                        with (root/r/'apm-filter-comparison').open('xb') as phase:\n                            phase.write(b'CASE_SENTINEL')")
    # An unchanged functional verdict can pass or fail independently of a missing interval witness.
    s=base.once(s,'        baseline_bracket=observer.latest if observer else None',"""        baseline_bracket=observer.latest if observer else None
        if observer and observer.overlap:
            from fixture_post_apm import report as paired_report
            paired_report('BASELINE',(observer.latest or {}).get('post_apm',{}))""")
    s=base.once(s,'            def limits(value):',"""            if observer and observer.overlap:
                from fixture_post_apm import report as paired_report
                paired_report(name,(observer.latest or {}).get('post_apm',{}))
            def limits(value):""")
    # Warm one independent stock, AEC-off (NS remains), and NS-off (AEC remains) room in separate namespaces.
    for case,mark in [('aec-off','A'),('ns-off','N'),('stock','S')]:
        dest=variants[case]
        if dest!=source:shutil.copytree(scripts,dest/'scripts',ignore=shutil.ignore_patterns('__pycache__'))
        new=base.once(s,"phase.write(b'CASE_SENTINEL')","phase.write(b'"+mark+"')");ast.parse(new)
        (dest/'scripts'/'run_native_gui_mix_lab.py').write_text(new)
    return variants
if __name__=='__main__':
    m=Path.cwd();ws=Path(os.environ['GITHUB_WORKSPACE']);tmp=Path(os.environ['RUNNER_TEMP'])
    base.check(m==ws/'member' and subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()==base.SOURCE and
               not subprocess.check_output(['git','status','--porcelain']),'fixed untouched checkout required')
    transform(m,tmp/'rh-gain-gui-stage',tmp)
    print('GPUI_PAIRED_APM_PREPARED exact member source with private paired aggregate callback and three fixed rooms')
