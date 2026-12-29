"""Read-only preflight: resolve build/review tools in the frozen canonical source, not its Cargo stage."""
import argparse
from pathlib import Path
import re
import subprocess

PATCH='tools/native-sdk/patches/no-g722-builtins.patch'
SHADERS='scripts/gpui_embedded_shaders.py'


def require(ok,reason):
    if not ok:raise ValueError(reason)


def canonical_tools(source,stage,revision):
    require(source.resolve()==source and stage.resolve()==stage and source.is_dir() and stage.is_dir() and
            not source.is_relative_to(stage) and not stage.is_relative_to(source),'distinct canonical root and Cargo-only source stage required')
    require(all((stage/n).is_file() and (stage/n).resolve()==stage/n for n in ('Cargo.toml','Cargo.lock')) and
            (stage/'crates').is_dir() and (stage/'crates').resolve()==stage/'crates','incomplete private Cargo stage')
    for n in ('scripts','tools'):
        p=stage/n
        require(not p.exists() and not p.is_symlink() and not getattr(p,'is_junction',lambda:False)(),
                'Cargo stage unexpectedly contains build or audit tooling')
    def git(*args):
        return subprocess.check_output(['git','-C',str(source),*args],stderr=subprocess.DEVNULL)
    require(re.fullmatch(r'[0-9a-f]{40}',revision) and git('rev-parse','HEAD').decode('ascii').strip()==revision and
            Path(git('rev-parse','--show-toplevel').decode('utf-8').strip()).resolve()==source,'wrong frozen canonical checkout')
    tools=[]
    for rel in (PATCH,SHADERS):
        file=source/rel
        require(file.is_file() and file.resolve()==file and not file.is_symlink() and
                0<file.stat().st_size<=500_000,'missing frozen native build or review tool')
        entry=git('ls-tree',revision,'--',rel).decode('utf-8').rstrip('\n')
        require(re.fullmatch(r'100(?:644|755) blob [0-9a-f]{40}\t'+re.escape(rel),entry) and
                file.read_bytes()==git('cat-file','blob',revision+':'+rel),'native build or review tool differs from frozen Git input')
        tools.append(file)
    from build_noffmpeg_windows import verified_g722_patch_bytes
    verified_g722_patch_bytes(tools[0])  # retain exact independent original G.722 patch digest
    return tuple(tools)


if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--source',required=True,type=Path)
    p.add_argument('--stage',required=True,type=Path);p.add_argument('--revision',required=True);a=p.parse_args()
    canonical_tools(a.source.resolve(),a.stage.resolve(),a.revision)
    print('GPUI_CANDIDATE_HELPERS_CANONICAL frozen_patch=1 frozen_shader_check=1 cargo_stage_tools=0 no_build_or_release')
