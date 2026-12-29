"""Diagnostic branch only. Change the already audited temporary test copy, never a package, source checkout or default product."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import stat

ARCHIVE='1b84005da1a0089470a5f3ff18b99ac1166f8feee5bd5d6e802059697befba09'
BRIDGE='53a1ad05d02ca78d4d79a4029d9d5a629745a71495bf210f71780874764d48cd'
LABEL=b'DISPOSABLE DEVICE-PROCESSING FIXTURE ONLY; NOT RELEASABLE'
ANNOTATION=b'// Private disposable capture-processing differential; stock is unchanged.'
OLD=b'''  audio_options.echo_cancellation = true;
  audio_options.auto_gain_control = true;
  audio_options.noise_suppression = true;'''
ALTERNATIVES=('stock','no-aec','no-ns','no-agc','all-off')
META='RH_OWNED_DEVICE_PROCESSING'


def need(value):
    if not value:raise ValueError('Refused non-disposable, unknown, changed or repeated fixture')


def transform(src):
    include=b'#include <memory>\n'
    need(src.count(OLD)==1 and src.count(include)==1 and ANNOTATION not in src and META.encode() not in src)
    out=src.replace(include,include+b'#include <cstdlib>\n#include <string_view>\n')
    return out.replace(OLD,b'  '+ANNOTATION+b'''
  const char* setting = std::getenv("RH_OWNED_DEVICE_PROCESSING");
  const std::string_view mode(setting ? setting : "");
  audio_options.echo_cancellation = mode != "no-aec" && mode != "all-off";
  audio_options.auto_gain_control = mode != "no-agc" && mode != "all-off";
  audio_options.noise_suppression = mode != "no-ns" && mode != "all-off";''')


def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(root,path,limit):
    p=root/path
    need(p.resolve()==p and root in p.parents and p.is_file() and not p.is_symlink() and
         stat.S_ISREG(p.stat().st_mode) and p.stat().st_nlink==1 and p.stat().st_size<=limit)
    return p.read_bytes()


def stage(root,temp,commit):
    home=Path(__file__).resolve().parents[1]
    need(root.is_absolute() and root.resolve()==root and temp.is_absolute() and temp.resolve()==temp and
         root.name=='rh-gain-gui-stage' and root.parent==temp and root.is_dir() and
         root!=home and home not in root.parents and root not in home.parents and
         not any((d/'.git').exists() for d in [root,*root.parents,root/'source']) and re.fullmatch('[a-f0-9]{40}',commit))
    marker=root/'REFUSE-DISTRIBUTION-DEVICE-PROCESSING-FIXTURE'
    need(not marker.exists() and not marker.is_symlink())
    prov=json.loads(read(root,'stage-prov.json',4000000))
    need(prov['source_commit']==commit and prov['schema']==1 and len(prov['path_packages'])==2)
    item=[i for i in prov['path_packages'] if (i['name'],i['version'])==('webrtc-sys','0.4.2')]
    need(len(item)==1 and item[0]['archive_sha256']==ARCHIVE and item[0]['patched_files']['src/peer_connection_factory.cpp']==BRIDGE)
    need(sha(read(root,'original-archives/webrtc-sys-0.4.2.crate',12000000))==ARCHIVE)
    need(read(root,'source/crates/media/.relayhush-participant-gain',128)==b'reviewed-pinned-remote-gain-v1\n')
    cpp='source/patched-upstream/webrtc-sys-0.4.2/src/peer_connection_factory.cpp'; main='source/crates/desktop/src/main.rs'
    code=read(root,cpp,150000); entry=read(root,main,1500000)
    need(sha(code)==BRIDGE and sha(entry)==prov['staged_crates_inventory']['desktop/src/main.rs'] and LABEL not in entry)
    anchor=b'        println!("GPUI workbench compiled: {}", cfg!(feature = "gpui-shell"));'
    need(entry.count(anchor)==1)
    modified=transform(code)
    with marker.open('xb') as f:f.write(LABEL+b'\n')
    (root/cpp).write_bytes(modified);(root/main).write_bytes(entry.replace(anchor,anchor+b'\n        println!("'+LABEL+b'");'))
    need(sha(read(root,cpp,150000))==sha(modified))
    print('DISPOSABLE_STAGE_CAPTURE_PROCESSING_DIFFERENTIAL_READY upstream_unchanged_in_product no_binary_export')


def selected_environment(env,who,mode,self_check):
    need(who in ('a','b','c') and mode in ALTERNATIVES and META not in env and LABEL in self_check.splitlines())
    if who=='a' and mode!='stock':return {**env,META:mode}
    return dict(env)

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--stage',type=Path,required=True)
    p.add_argument('--temporary-root',type=Path,required=True);p.add_argument('--source-commit',required=True)
    args=p.parse_args();stage(args.stage,args.temporary_root,args.source_commit)
