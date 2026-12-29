"""Find compiler-reported member/server paths; emit only hashes/sizes, not packages or recordings."""
from pathlib import Path
import hashlib,json,os,sys
from prepare import require,STOCK,FIXED,REL
def main(action,mode):
    root=Path(os.environ['RUNNER_TEMP']).resolve()
    sys.path.insert(0,str(Path.cwd()/'scripts'))
    from run_native_gui_mix_lab import exact_binary
    require(mode in ('stock','candidate') and action in ('hold','verify'),'unknown build')
    factory=root/'rh-gain-gui-stage'/'source'/'patched-upstream'/'webrtc-sys-0.4.2'/REL
    require(hashlib.sha256(factory.read_bytes()).hexdigest()==(STOCK if mode=='stock' else FIXED),'changed factory source')
    doc={}
    for prefix,name in [('desktop','relayhush-desktop'),('control','relayhush-server')]:
        p=exact_binary(root/('relayhush-'+prefix+'-build.jsonl'),name)
        require(not p.is_symlink() and 1024*1024<p.stat().st_size<256*1024*1024,'unexpected development file')
        with p.open('rb') as f:h=hashlib.file_digest(f,'sha256').hexdigest()
        doc[name]=(p.stat().st_size,h)
    content=json.dumps(doc,sort_keys=True)
    save=root/'rh-fixed-member-fingerprints.json'
    if action=='hold':
        with save.open('x') as out:out.write(content)
        print('GPUI_UNINSTRUMENTED_BUILD '+mode+' '+content)
    else:require(save.read_text()==content,'member or server bytes changed during the rooms')
if __name__=='__main__':main(*sys.argv[1:])
