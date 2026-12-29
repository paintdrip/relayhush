import ast,hashlib,os,shutil,subprocess
from pathlib import Path
SOURCE='520fd3b2918e21ed5fa0a29bba8714acc965f462'
PIN={'gui_speech_call.py':'d702df59849255d56b8304fbc486977d2ea68d1bb5c9be244318aaf8f46bca46',
     'gui_speech_witness.py':'7564deae2af54d6e46940e3e5672316ec87b7c4885dc74507a0baf2b22d275a7',
     'run_two_peer_media_lab.py':'e08ac7111c34b52bec86bc1bfa6df3621ce1bb99a188c3f4a2ebaad7c082fdcf',
     'run_isolated_gpui_mix.sh':'d24b83a0cee63af14a209a4f95d3a49069c927e8ce16ad77c799c5b9884d4921',
     'run_native_gui_mix_lab.py':'d68a28a7fd3482faffc1b13cf7d3bb365abe88c8a9c92b7172b1998d5b47801f'}
def once(s,was,new):
    if s.count(was)!=1:raise ValueError('pinned harness changed')
    return s.replace(was,new,1)
def transform(member,harness):
    if harness.exists() or harness.is_symlink():raise ValueError('fresh private harness required')
    for f,h in PIN.items():
        p=member/'scripts'/f
        if p.is_symlink() or hashlib.sha256(p.read_bytes()).hexdigest()!=h:raise ValueError('source checksum')
    s=(member/'scripts'/'gui_speech_call.py').read_text()
    s=once(s,'open_mics,*,after_listen=None,prearmed=None):','open_mics,*,window,after_listen=None,prearmed=None):')
    s=once(s,'    try:return judge_turn(sender,sample,pcm,heard)',"""    if prearmed is not None:raise LabError('FAIL_RESIDENT_COLD_SCENARIO_ONLY')
    from bounded_window import judge
    try:return judge(sample,pcm,clock,sender,heard,window)""")
    s=once(s,'open_mics,after_listen=after_listen,prearmed=prearmed)','open_mics,window=window,after_listen=after_listen,prearmed=prearmed)')
    s=once(s,'    ratio_a,ratio_b,relative=check_local_gain(baseline,adjusted)',"""    _,_,ordinary_relative=check_local_gain(baseline.original,adjusted.original)
    print(f'GPUI_RESIDENT_INDEPENDENT_ORDINARY_GAIN simultaneous={ordinary_relative:.3f}',flush=True)
    ratio_a,ratio_b,relative=check_local_gain(baseline,adjusted)""")
    # Keep every real GUI operation AND the canonical cold player+recorder pair. Arm only private null-monitor
    # readers once before the originally mandated initial all-muted check, never after a Listen or Unmute click.
    anchor='    raw=lab.capture(root,envs,processes,seconds=2,include_fixture_inputs=True)'
    if s.count(anchor)!=1:raise ValueError('initial privacy gate changed')
    i=s.index(anchor);s=s[:i]+"    from bounded_window import PrivateWindow\n    with PrivateWindow(root,envs) as window:\n"+''.join('    '+line if line.strip() else line for line in s[i:].splitlines(keepends=True))
    ast.parse(s)
    shutil.copytree(member/'scripts',harness/'scripts',ignore=shutil.ignore_patterns('__pycache__'))
    dest=harness/'scripts';(dest/'gui_speech_call.py').write_text(s)
    shutil.copyfile(Path(__file__).with_name('bounded_window.py'),dest/'bounded_window.py')
if __name__=='__main__':
    m=Path.cwd();ws=Path(os.environ['GITHUB_WORKSPACE']);tmp=Path(os.environ['RUNNER_TEMP'])
    if m!=ws/'member' or subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()!=SOURCE or subprocess.check_output(['git','status','--porcelain']):raise ValueError('unchanged fixed source required')
    transform(m,tmp/'rh-resident-window')
    subprocess.run(['/usr/bin/python3','-B','-m','unittest','discover','-s',str(Path(__file__).parent),'-p','test_*.py'],check=True)
