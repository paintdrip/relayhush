#!/usr/bin/env python3
"""Reproduce the exact 16 held GPUI shaders using pinned compiler discovery.

No source/object/PE export and no GPUI compiler override. Independent
reproduction is compiler/byte identity evidence, not a rights clearance.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import tarfile
import tempfile

import build_noffmpeg_windows as builder
import gpui_embedded_shaders as shaders

PINS={
    'gpui_renderer_d3d11-0.3.0':'45d177a9bb51b2ce8ec40209b89bee463d9571e4cb6844546ee8455512e07447',
    'find-msvc-tools-0.1.18':'4bdf85a5bc8b49a7a104626cda0d7687a65acf630529b5486b88f92a0d1160c1'
}
DISCOVERY_SOURCE='''fn main() {
 let sdk=find_msvc_tools::find_windows_sdk("x86_64").expect("SDK");
 let fxc=sdk.path().map(|p|p.join("fxc.exe")).find(|p|p.is_file()).expect("fxc");
 println!("{}",sdk.sdk_version());
 println!("{}",fxc.display());
}
'''


class ShaderBindingError(ValueError):
    pass


def require(ok, label):
    if not ok:raise ShaderBindingError(label)


def windows_env_value(env,name):
    # os.environ is case-insensitive on Windows, but builder.clean_env
    # returns a plain dict (actual hosted keys are uppercase).
    matches=[value for key,value in env.items() if key.casefold()==name.casefold()]
    require(len(matches)==1 and bool(matches[0]),'SHADER_BINDING_REQUIRED_WINDOWS_ENV')
    return matches[0]


def file_record(path):
    require(path.is_file() and path.resolve()==path and not path.is_symlink(),'SHADER_BINDING_INPUT_REDIRECTED')
    with path.open('rb') as f:
        return {'size':path.stat().st_size,'sha256':hashlib.file_digest(f,'sha256').hexdigest()}


def shader_command(compiler, source, output, release):
    require(output.name in shaders.NAMES,'SHADER_BINDING_UNKNOWN_OBJECT')
    module,suffix=output.stem.rsplit('_',1)
    entry=module+('_vertex' if suffix=='vs' else '_fragment')
    return [str(compiler),'/nologo','/T',suffix+'_4_1','/E',entry,'/Fo',str(output),
            *(['/O3'] if release else ['/Od','/Zi']),str(source)]


def compare_output_rows(held, actual):
    def keyed(rows):
        require(len(rows)==16 and {row['source_object'] for row in rows}==shaders.NAMES,'SHADER_BINDING_OBJECT_SET')
        return {row['source_object']:row for row in rows}
    require(keyed(held)==keyed(actual),'SHADER_BINDING_RECOMPILED_OBJECT_DIFFERS')


def archive(cargo_home, identity):
    matches=list((cargo_home/'registry/cache').glob('*/'+identity+'.crate'))
    require(len(matches)==1,'SHADER_BINDING_ARCHIVE_IDENTITY')
    path=matches[0]
    require(file_record(path)['sha256']==PINS[identity],'SHADER_BINDING_ARCHIVE_HASH')
    return path


def source_file(cargo_home, identity, name, archive_path):
    matches=list((cargo_home/'registry/src').glob('*/'+identity+'/'+name))
    require(len(matches)==1,'SHADER_BINDING_SOURCE_IDENTITY')
    path=matches[0];pin=file_record(path)
    with tarfile.open(archive_path,'r:gz') as f:
        info=f.getmember(identity+'/'+name)
        require(info.isfile() and 0<info.size<=4*1024*1024,'SHADER_BINDING_ARCHIVE_MEMBER')
        raw=f.extractfile(info).read()
    require(pin=={'size':len(raw),'sha256':hashlib.sha256(raw).hexdigest()},'SHADER_BINDING_SOURCE_BYTES')
    return path,pin


def discovery_rlib(trace,target):
    files=set()
    for line in trace.read_text(encoding='utf-8-sig').splitlines():
        if not line.strip():continue
        row=json.loads(line)
        if row.get('reason')!='compiler-artifact':continue
        if row.get('package_id','').endswith('#find-msvc-tools@0.1.18') and row.get('target',{}).get('name')=='find_msvc_tools':
            for value in row['filenames']:
                p=Path(value)
                if p.suffix=='.rlib':
                    require(p.is_relative_to(target) and p.resolve()==p and p.is_file(),'SHADER_BINDING_DISCOVERY_ARTIFACT_PATH')
                    files.add(p)
    require(files,'SHADER_BINDING_DISCOVERY_ARTIFACT_MISSING')
    # Both host/target compiler artifacts may be present. The same pinned
    # package and exact feature-free selection algorithm is used independently.
    return sorted(files)[0]


def run(args,env,cwd,timeout=30):
    result=subprocess.run(args,env=env,cwd=cwd,stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=timeout)
    require(result.returncode==0,'SHADER_BINDING_COMPILER_FAILED')
    return result.stdout


def reproduce(target,exe,trace,held_path,dest,release,env=None):
    e=builder.clean_env(os.environ if env is None else env)
    require(sys.platform=='win32' and os.environ.get('GITHUB_ACTIONS')=='true' and
            os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted' and os.environ.get('GITHUB_REPOSITORY')=='paintdrip/relayhush' and
            os.environ.get('GITHUB_RUN_ATTEMPT')=='1','SHADER_BINDING_HOST_SCOPE')
    require(not dest.exists() and dest.parent.resolve()==dest.parent and
            not any((env or os.environ).get(k) for k in ('GPUI_FXC_PATH','GPUI_SHADERS_DIR')),'SHADER_BINDING_NO_OVERRIDE')
    target=target.resolve();exe=exe.resolve()
    held=json.loads(held_path.read_text(encoding='utf-8-sig'))
    profile='release' if release else 'debug'
    require(held['profile']==profile and exe.parent.name==profile,'SHADER_BINDING_PROFILE_MISMATCH')
    shaders.recheck(target,exe,held,file_record(exe))
    print('SHADER_BINDING_STAGE_HELD_PE_RECHECK',flush=True)
    cargo_home=Path(e.get('CARGO_HOME',str(Path.home()/'.cargo'))).resolve()
    renderer='gpui_renderer_d3d11-0.3.0';finder='find-msvc-tools-0.1.18'
    original=archive(cargo_home,renderer);discovery=archive(cargo_home,finder)
    print('SHADER_BINDING_STAGE_PINNED_ARCHIVES',flush=True)
    hlsl,hlsl_pin=source_file(cargo_home,renderer,'src/shaders.hlsl',original)
    _,build_pin=source_file(cargo_home,renderer,'build.rs',original)
    print('SHADER_BINDING_STAGE_PINNED_SOURCE',flush=True)
    rlib=discovery_rlib(trace,target)
    print('SHADER_BINDING_STAGE_DISCOVERY_ARTIFACT',flush=True)
    sdk_root=(Path(windows_env_value(e,'ProgramFiles(x86)'))/'Windows Kits/10').resolve()
    require(sdk_root.is_dir(),'SHADER_BINDING_WINDOWS_SDK')
    e['RUSTUP_TOOLCHAIN']=builder.RUST
    with tempfile.TemporaryDirectory(prefix='rh-shader-discovery-',dir=dest.parent) as temp:
        private=Path(temp).resolve()
        source=private/'main.rs';source.write_text(DISCOVERY_SOURCE,encoding='ascii')
        helper=private/'discover.exe'
        version=run(['rustc','-Vv'],e,private).decode()
        require('commit-hash: '+builder.RUST_COMMIT in version,'SHADER_BINDING_RUSTC_IDENTITY')
        run(['rustc','--edition=2021',str(source),'--extern','find_msvc_tools='+str(rlib),
             '-L','dependency='+str(rlib.parent),'-o',str(helper)],e,private,timeout=60)
        lines=run([str(helper)],e,private).decode('utf-8').splitlines()
        print('SHADER_BINDING_STAGE_REAL_SDK_DISCOVERY',flush=True)
        require(len(lines)==2 and re.fullmatch(r'10\.\d+\.\d+\.\d+',lines[0]),'SHADER_BINDING_SDK_VERSION')
        fxc=Path(lines[1]).resolve();require(fxc.name.lower()=='fxc.exe' and fxc.is_relative_to(sdk_root),'SHADER_BINDING_SDK_COMPILER_OUTSIDE_ROOT')
        pin=file_record(fxc)
        with fxc.open('rb') as f:
            data=f.read(64);require(len(data)==64 and data[:2]==b'MZ','SHADER_BINDING_FXC_PE')
            offset=struct.unpack_from('<I',data,60)[0];f.seek(offset)
            pe=f.read(6);require(pe[:4]==b'PE\0\0' and pe[4:] in (b'\x64\x86',b'\x4c\x01'),'SHADER_BINDING_FXC_PE_MACHINE')
        reproduced=[]
        for name in sorted(shaders.NAMES):
            output=private/name
            run(shader_command(fxc,hlsl,output,release),e,hlsl.parents[1])
            require(shaders.dxbc(output.read_bytes()),'SHADER_BINDING_DXBC_FORMAT')
            reproduced.append({'source_object':name,**file_record(output)})
        print('SHADER_BINDING_STAGE_16_OBJECTS_COMPILED',flush=True)
        compare_output_rows(held['objects'],reproduced)
        unique,duplicates=shaders.exact_object_groups(reproduced,profile)
        require((unique,duplicates)==(held['unique_objects'],held['duplicate_groups']),
                'SHADER_BINDING_RECOMPILED_EQUIVALENCE_DIFFERS')
        require(file_record(fxc)==pin and file_record(hlsl)==hlsl_pin,'SHADER_BINDING_SOURCE_OR_COMPILER_CHANGED')
        dll=fxc.with_name('d3dcompiler_47.dll')
        compiler={'sdk_version':lines[0],'relative_path':fxc.relative_to(sdk_root).as_posix(),'file':pin,
                  'adjacent_d3dcompiler_47':file_record(dll) if dll.is_file() else None}
    shaders.recheck(target,exe,held,file_record(exe))
    result={'schema':1,'status':'exact-16-renderer-objects-reproduced-not-rights-approval',
            'executable':file_record(exe),'held_shader_receipt':file_record(held_path),
            'renderer_archive_sha256':PINS[renderer],'discovery_archive_sha256':PINS[finder],
            'source_files':{'src/shaders.hlsl':hlsl_pin,'build.rs':build_pin},
            'discovery_artifact':file_record(rlib),'compiler':compiler,
            'profile':profile,'objects':reproduced,'unique_objects':unique,'duplicate_groups':duplicates}
    with dest.open('x',encoding='utf-8',newline='\n') as f:json.dump(result,f,sort_keys=True,indent=2);f.write('\n')
    print('GPUI_EXACT_SHADER_COMPILER_REPRODUCTION_PASS objects=16 unique_byte_streams='+str(unique)+' profile='+result['profile']+' no_binary_export',flush=True)
    return result


if __name__=='__main__':
    a=argparse.ArgumentParser(description=__doc__)
    for name in ('target','exe','trace','held','output'):
        a.add_argument('--'+name,required=True,type=Path)
    a.add_argument('--release',action='store_true')
    x=a.parse_args()
    try:reproduce(x.target,x.exe,x.trace,x.held,x.output,x.release)
    except (ShaderBindingError,ValueError,OSError,KeyError,subprocess.SubprocessError,tarfile.TarError) as exc:
        # Our fixed source labels only, never raw compiler/path/environment.
        label=str(exc) if isinstance(exc,ShaderBindingError) and re.fullmatch(r'SHADER_BINDING_[A-Z0-9_]+',str(exc)) else type(exc).__name__
        raise SystemExit('SHADER_COMPILER_BINDING_BLOCKED '+label) from None
