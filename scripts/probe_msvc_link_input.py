#!/usr/bin/env python3
"""Exercise the actual final link-report preflight without a native SDK or export."""
import os
import json
from pathlib import Path
import sys
import struct
import tempfile
import build_noffmpeg_windows as builder
import rights_review_material as rights
import msvc_verbose_link as verbose
import msvc_license_identity as legal


def main():
    e=os.environ
    builder.require(sys.platform=='win32' and all(e.get(k)==v for k,v in {'GITHUB_ACTIONS':'true','RUNNER_OS':'Windows','RUNNER_ENVIRONMENT':'github-hosted','GITHUB_REPOSITORY':'paintdrip/relayhush','GITHUB_RUN_ATTEMPT':'1'}.items()) and e.get('GITHUB_EVENT_NAME') in {'pull_request','workflow_dispatch'},'MSVC_PROBE_SCOPE')
    temp=Path(e['RUNNER_TEMP']).resolve()
    with tempfile.TemporaryDirectory(prefix='rh-link-fixture-',dir=temp) as td:
        root=Path(td).resolve();(root/'evidence').mkdir()
        r=builder.Runner(root,temp,builder.clean_env(e))
        vswhere=builder.locate(Path(e['ProgramFiles(x86)'])/'Microsoft Visual Studio/Installer/vswhere.exe')
        vs_out=r.run('fixture_vs_install',[vswhere,'-latest','-products','*','-version','[17.0,18.0)','-requires','Microsoft.VisualStudio.Component.VC.Tools.x86.x64','-property','installationPath'],seconds=30)
        vs=Path(vs_out.read_text(encoding='utf-8-sig').strip()).resolve()
        linker,_=builder.msvc_release_tools(vs)
        print('MSVC_INSTALLED_LICENSE_IDENTITY '+json.dumps(legal.observe(vswhere,vs,linker.parents[3],r.env),sort_keys=True)+' factual_only',flush=True)
        fixture,rsp,map_file=builder.msvc_link_input_preflight(r,linker)
        roots={'build':fixture}
        raw=map_file.read_bytes()
        mapped=rights.normalize_tool_text(raw,roots)
        rows=rights.rsp_rows(rsp.read_bytes(),roots,rights.observe_local)
        builder.require(len(rows)==2 and all(row['status']=='retained-and-hashed' for row in rows) and
                        len(rights.text(raw,rights.MAX_TOOL_TEXT,utf16=True).splitlines())==len(mapped.decode().splitlines()),
                        'MSVC_RIGHTS_PROJECTION_FIXTURE_ROWS')
        print('MSVC_RIGHTS_TEXT_PROJECTION_ACTUAL_FIXTURE_PASS input_rows=2 map_lines='+str(len(mapped.decode().splitlines()))+' no_export',flush=True)
        # Actual minimal Rust final-bin link, before the costly SDK/product
        # build, to distinguish a vendor full-path-report spelling from a
        # project-specific input. No attempt to resolve or waive unknown rows.
        rust_fixture=root/'rust-link-input-fixture'
        rust_fixture.mkdir()
        source=rust_fixture/'fixture.rs';source.write_text('fn main() { std::hint::black_box(7u32); }\n',encoding='ascii')
        rust_map=rust_fixture/'fixture.map';rust_rsp=rust_fixture/'fixture.rsp';rust_exe=rust_fixture/'fixture.exe'
        ver=r.run('fixture_rust_toolchain',['rustc','+'+builder.RUST,'-Vv'],cwd=rust_fixture,seconds=30)
        builder.require(builder.RUST_COMMIT in ver.read_text(encoding='utf-8-sig'),'MSVC_RUST_FIXTURE_COMPILER_PIN')
        r.run('fixture_rust_link',['rustc','+'+builder.RUST,'--edition=2024','--target',builder.TARGET,str(source),
              '-C','target-feature=+crt-static','-C','save-temps=yes','-C','linker='+str(linker),
              '--error-format=json','-W','linker-messages','-W','linker-info','-C','link-arg=/VERBOSE:LIB',
              '-C','link-arg=/MAP:'+str(rust_map),'-C','link-arg=/LINKREPROFULLPATHRSP:'+str(rust_rsp),
              '-o',str(rust_exe)],cwd=rust_fixture,seconds=90)
        with builder.locate(rust_exe).open('rb') as binary:
            header=binary.read(64);builder.require(len(header)==64 and header[:2]==b'MZ','MSVC_RUST_FIXTURE_PE')
            binary.seek(struct.unpack_from('<I',header,60)[0])
            builder.require(binary.read(6)==b'PE\x00\x00\x64\x86','MSVC_RUST_FIXTURE_X64_PE')
        # Capture the successful *same-link* official Rust linker diagnostic.
        # It never leaves this disposable host; log only fixed aggregate facts.
        verbose_text=None
        try:
            verbose_text=verbose.rust_verbose_diagnostic((root/'evidence/fixture_rust_link.stderr').read_bytes())
            print('MSVC_RUST_VERBOSE_LINK_PRIVATE_FACTS '+json.dumps(verbose.verbose_link_facts(verbose_text),sort_keys=True)+' no_export',flush=True)
        except verbose.VerboseLinkError as exc:
            print('MSVC_RUST_VERBOSE_LINK_CAPTURE_BLOCKED '+str(exc)+' no_input_waiver',flush=True)
        rust_raw=builder.locate(rust_rsp).read_bytes()
        shape=builder.link_input_report_shapes(rust_raw)
        print('MSVC_RUST_LINK_INPUT_FORMAT_PRIVATE_FACTS '+json.dumps(shape,sort_keys=True)+' no_export',flush=True)
        try:
            actual_inputs=builder.read_link_input_report(rust_raw)
            builder.require(len(actual_inputs)==shape.get('line_count'),'MSVC_RUST_FIXTURE_INPUT_COUNT')
            print('MSVC_RUST_LINK_INPUT_FORMAT_COMPLETE_PARSE (not legal/input proof)',flush=True)
        except builder.BuildError as exc:
            label=str(exc)
            builder.require(label.startswith('FINAL_LINK_INPUT_'),'MSVC_RUST_FIXTURE_UNEXPECTED_FAILURE')
            print('MSVC_RUST_LINK_INPUT_FORMAT_STILL_BLOCKED '+label+' no_input_waiver',flush=True)
            raise SystemExit(1)
        rust_sysroot=r.run('fixture_rust_sysroot',['rustc','+'+builder.RUST,'--print','sysroot'],cwd=rust_fixture,seconds=30)
        installed={'msvc':linker.parents[3],
                   'windows-sdk':(Path(e['ProgramFiles(x86)'])/'Windows Kits/10/Lib').resolve(),
                   'rust-toolchain':Path(rust_sysroot.read_text(encoding='utf-8-sig').strip()).resolve()}
        known={**installed,'build':rust_fixture.resolve(),'scratch':Path(e.get('TEMP',str(temp))).resolve()}
        if temp!=known['scratch']:known['runner-temp']=temp
        try:
            actual_map=builder.locate(rust_map).read_bytes()
            normalized_map=rights.normalize_tool_text(actual_map,known,linked_map=True)
            actual_map_text=rights.text(actual_map,rights.MAX_LINK_MAP_TEXT,utf16=True)
            if verbose_text is None:raise verbose.VerboseLinkError('VERBOSE_RUST_CAPTURE_ABSENT')
            normal_search=rights.normalize_tool_text(verbose_text.encode('utf-8'),known)
            builder.require(len(normal_search.decode().splitlines())==len(verbose_text.splitlines()),
                            'MSVC_RUST_FIXTURE_SEARCH_LINE_COUNT')
            # Exercise the actual Cargo compiler-message JSON transport used
            # by the full desktop/server trace; no dependencies or network.
            cargo_fixture=root/'cargo-link-capture'
            (cargo_fixture/'src').mkdir(parents=True)
            (cargo_fixture/'Cargo.toml').write_text('[package]\nname="fixture-link-capture"\nversion="0.0.0"\nedition="2024"\n',encoding='ascii')
            (cargo_fixture/'src/main.rs').write_text('fn main() { std::hint::black_box(7u32); }\n',encoding='ascii')
            cargo_trace=r.run('fixture_cargo_verbose_capture',['cargo','+'+builder.RUST,'rustc','--offline','--release',
                '--target',builder.TARGET,'--message-format=json','--','-C','target-feature=+crt-static',
                '-C','linker='+str(linker),'-W','linker-messages','-W','linker-info','-C','link-arg=/VERBOSE:LIB'],
                cwd=cargo_fixture,seconds=120)
            cargo_body=verbose.rust_verbose_diagnostic(cargo_trace.read_bytes(),cargo_target='fixture-link-capture')
            cargo_facts=verbose.verbose_link_facts(cargo_body)
            builder.require(cargo_facts['libraries']>0 and cargo_facts['unknown_search']==0 and
                            cargo_facts['unmatched_loaded']==0 and
                            cargo_facts['standard_runtime_searched_paths'].get('libucrt')==1,
                            'MSVC_CARGO_VERBOSE_TRANSPORT_INCOMPLETE')
            print('MSVC_CARGO_VERBOSE_TRANSPORT_ACTUAL_PASS '+json.dumps(cargo_facts,sort_keys=True)+' no_export',flush=True)
            ar,_=builder.inspector_paths(Path(e['ProgramFiles']))
            version=r.run('fixture_runtime_ar_version',[ar,'--version'],cwd=rust_fixture,seconds=30)
            builder.llvm_inspector_version(version.read_text(encoding='utf-8-sig'))
            inspector_hash=builder.sha(ar)
            # Known own archive fixture: two real COFF objects deliberately
            # share a basename. The official archive dictionary must bind
            # the two distinct own symbols to the exact original bytes.
            duplicate_a=rust_fixture/'dup-a'/'duplicate.obj';duplicate_b=rust_fixture/'dup-b'/'duplicate.obj'
            duplicate_a.parent.mkdir();duplicate_b.parent.mkdir()
            duplicate_a.write_bytes(builder.coff_probe_object([('fixture_duplicate_a',1,2)]))
            duplicate_b.write_bytes(builder.coff_probe_object([('fixture_duplicate_b',1,2)]))
            duplicate_archive=rust_fixture/'duplicate-fixture.lib'
            builder.inspection_run(r,'fixture_duplicate_archive',[ar,'qc','--format=coff',duplicate_archive,duplicate_a,duplicate_b],seconds=30)
            duplicate_listing=builder.inspection_run(r,'fixture_duplicate_listing',[ar,'t',duplicate_archive],seconds=30)
            duplicate_map=('0001:00000000 fixture_duplicate_a 0000000000000000 f duplicate-fixture:duplicate.obj\n'
                           '0001:00000001 fixture_duplicate_b 0000000000000001 f duplicate-fixture:duplicate.obj')
            duplicate_receipt=verbose.exact_archive_member_receipt(duplicate_listing.read_bytes(),['duplicate.obj'],
                duplicate_archive,{'size':duplicate_archive.stat().st_size,'sha256':builder.sha(duplicate_archive)},
                'duplicate-fixture',duplicate_map)
            builder.require(len(duplicate_receipt['duplicate_groups'])==1 and
                duplicate_receipt['duplicate_groups'][0]['resolution']=='map-symbol-directory-membership' and
                len(duplicate_receipt['duplicate_groups'][0]['selected_archive_indices'])==2,
                'MSVC_DUPLICATE_ARCHIVE_FIXTURE_IDENTITY')
            print('MSVC_OWN_DUPLICATE_ARCHIVE_DICTIONARY_ACTUAL_PASS two_coff_members_both_original no_export',flush=True)
            def archive_reader(index,path):
                return r.run('fixture_runtime_archive_members_'+str(index),[ar,'t',path],cwd=rust_fixture,seconds=60).read_bytes()
            proof=verbose.prove_runtime_link('desktop',rust_raw,actual_map_text,verbose_text,
                installed,known,archive_reader,rights.observe_local)
            builder.require(builder.sha(ar)==inspector_hash,'MSVC_RUNTIME_FIXTURE_INSPECTOR_CHANGED')
            observed=proof['observed']
            for row in observed['map_runtime_alias_bindings']:
                print('MSVC_RUST_RUNTIME_ARCHIVE_PROOF '+json.dumps(
                    verbose.archive_proof_facts(row),sort_keys=True)+' no_export',flush=True)
            builder.require(len(actual_map_text.splitlines())==len(normalized_map.decode().splitlines()),
                            'MSVC_RUST_FIXTURE_MAP_COUNT')
            print('MSVC_RUST_FULL_INPUT_PREFLIGHT_PASS rsp='+str(len(proof['rsp_rows']))+
                  ' search='+str(len(proof['search_rows']))+' map_lines='+str(len(actual_map_text.splitlines()))+
                  ' installed='+str(len(observed['selected_installed_libraries']))+' no_export',flush=True)
        except (builder.BuildError,rights.ReviewMaterialError,verbose.VerboseLinkError) as exc:
            print('MSVC_RUST_FULL_INPUT_PREFLIGHT_BLOCKED '+str(exc)+' no_input_waiver',flush=True)
            raise SystemExit(1)
    print('MSVC_FINAL_LINK_INPUT_PREFLIGHT_PASS actual_x64_two_objects_and_rust_no_sdk_no_export',flush=True)

if __name__=='__main__':main()
