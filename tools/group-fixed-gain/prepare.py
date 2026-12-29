"""Last two verified-flag comparisons: turn AGC off, keep noise suppression on in both."""
import ast,hashlib,importlib.util,os,shutil,subprocess
from pathlib import Path
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('paired_fixed_stage',HERE.parent/'group-paired-apm'/'prepare.py')
pair=importlib.util.module_from_spec(spec);spec.loader.exec_module(pair)
once,check=pair.base.once,pair.base.check
def transform(member,stage,tmp):
    ruled={'gain-off':('G','stock','S'),'headset':('H','aec-off','A')}
    for k in ruled:check(not (tmp/('rh-fixed-apm-'+k)).exists(),'fresh control needed')
    legacy=pair.transform(member,stage,tmp)
    c=stage/'source'/'patched-upstream'/'webrtc-sys-0.4.2'/pair.base.REL
    h=c.parent/'rh_fixture_pair.h'
    check(h.read_bytes()==(HERE.parent/'group-paired-apm'/'paired.h').read_bytes(),'paired observer source must match')
    s=once(h.read_text(),"(v[0]=='S'||v[0]=='A'||v[0]=='N')","(v[0]=='G'||v[0]=='H')");h.write_text(s)
    s=once(c.read_text(),"""  audio_options.echo_cancellation = fixture_case != 'A';
  audio_options.auto_gain_control = true;
  audio_options.noise_suppression = fixture_case != 'N';""","""  audio_options.echo_cancellation = fixture_case != 'H';
  audio_options.auto_gain_control = fixture_case != 'G' && fixture_case != 'H';
  audio_options.noise_suppression = true;""")
    c.write_text(s)
    for k,(mark,old,was) in ruled.items():
        dest=tmp/('rh-fixed-apm-'+k);shutil.copytree(legacy[old],dest)
        p=dest/'scripts/run_native_gui_mix_lab.py';s=once(p.read_text(),"phase.write(b'"+was+"')","phase.write(b'"+mark+"')");ast.parse(s);p.write_text(s)
    # No room uses an unrecognized marker or a different executable. Previous, independent classes aren't rerun.
if __name__=='__main__':
    m=Path.cwd();ws=Path(os.environ['GITHUB_WORKSPACE']);tmp=Path(os.environ['RUNNER_TEMP'])
    check(m==ws/'member' and subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()==pair.base.SOURCE and
          not subprocess.check_output(['git','status','--porcelain']),'fixed untouched checkout required')
    transform(m,tmp/'rh-gain-gui-stage',tmp);print('GPUI_PAIRED_FIXED_GAIN_PREPARED both rooms retain noise suppression; no product option')
