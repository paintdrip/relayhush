import ast,hashlib,os,shutil,subprocess
from pathlib import Path
SOURCE='520fd3b2918e21ed5fa0a29bba8714acc965f462'
PIN={'run_two_peer_media_lab.py':'e08ac7111c34b52bec86bc1bfa6df3621ce1bb99a188c3f4a2ebaad7c082fdcf','gui_speech_call.py':'d702df59849255d56b8304fbc486977d2ea68d1bb5c9be244318aaf8f46bca46','gui_speech_witness.py':'7564deae2af54d6e46940e3e5672316ec87b7c4885dc74507a0baf2b22d275a7','gui_capture_clock.py':'8261119101627274f2939f093b23dcc22e34ca4eca67dce7adc01af9713cc2d3','run_isolated_gpui_mix.sh':'d24b83a0cee63af14a209a4f95d3a49069c927e8ce16ad77c799c5b9884d4921','run_native_gui_mix_lab.py':'d68a28a7fd3482faffc1b13cf7d3bb365abe88c8a9c92b7172b1998d5b47801f'}
def once(s,old,new):
    if s.count(old)!=1:raise ValueError('upstream harness changed')
    return s.replace(old,new,1)
def transform(member,harness):
    if harness.exists():raise ValueError('fresh private harness required')
    for k,v in PIN.items():
        if hashlib.sha256((member/'scripts'/k).read_bytes()).hexdigest()!=v:raise ValueError('upstream checksum')
    shutil.copytree(member/'scripts',harness/'scripts',ignore=shutil.ignore_patterns('__pycache__'))
    dest=harness/'scripts';shutil.copyfile(Path(__file__).with_name('align.py'),dest/'group_aligned_clock.py')
    # pacat assigns its RECORD fragsize from latency-msec; do not touch the member, generated player or unclocked reader.
    p=dest/'run_two_peer_media_lab.py';s=p.read_text()
    s=once(s,"'--format=s16le', '--device='+device, '--latency-msec=100'],","'--format=s16le', '--device='+device, '--latency-msec=12' if delivery_clock is not None else '--latency-msec=100'],")
    ast.parse(s);p.write_text(s)
    p=dest/'gui_speech_witness.py';s=p.read_text()
    s=once(s,'lab.capture(root,envs,processes,seconds=seconds,include_fixture_inputs=True,delivery_clock=delivery_clock)','lab.capture(root,envs,processes,seconds=seconds+3,include_fixture_inputs=True,delivery_clock=delivery_clock)')
    ast.parse(s);p.write_text(s)
    p=dest/'gui_speech_call.py';s=p.read_text()
    needle='    try:return judge_turn(sender,sample,pcm,heard)'
    s=once(s,needle,"    from group_aligned_clock import compare\n    if prearmed is not None:raise LabError('FAIL_GROUP_OVERLAY_NOT_COLD')\n    try:return compare(sample,pcm,clock,sender,heard)")
    ast.parse(s);p.write_text(s)
if __name__=='__main__':
    m=Path.cwd();ws=Path(os.environ['GITHUB_WORKSPACE']);tmp=Path(os.environ['RUNNER_TEMP'])
    if m!=ws/'member' or subprocess.check_output(['git','rev-parse','HEAD'],text=True).strip()!=SOURCE or subprocess.check_output(['git','status','--porcelain']):raise ValueError('unchanged fixed member required')
    dest=tmp/'rh-private-clock-harness';transform(m,dest)
    subprocess.run(['/usr/bin/python3','-B','-m','unittest','discover','-s',str(Path(__file__).parent),'-p','test_*.py'],env=os.environ|{'RH_GROUP_MEMBER':str(m)},check=True)
