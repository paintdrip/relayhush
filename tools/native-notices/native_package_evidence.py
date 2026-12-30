#!/usr/bin/env python3
"""Read-only private native candidate inventory + independently reviewed closed ZIP gate.
Never writes the source/build trees, invokes publication, downloads a SDK or grants legal clearance.
"""
import argparse
import hashlib
from html import escape
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import sys
import zipfile
from urllib.parse import quote

import inventory
import staged_bridge
import gpui_candidate_sources as selected_sources
from derive_expected_graph import derive as derive_expected_graph
from derive_renderer_model import derive as derive_renderer_model

HERE=Path(__file__).resolve().parent
REFERENCE=HERE/'native-source-notice-reference.json'
NO_G722_PATCH_SHA='9aeb0e35155819d8ef97712de5da261734f1538a3c9bd69e505c8bc189bb4e5e'
TARGET=inventory.TARGET
EXES={'relayhush-desktop.exe','relayhush-server.exe'}
ROOT_TEXT={'LICENSE','WINDOWS-NATIVE-PREVIEW.md','native-components.json','sbom-desktop.cdx.json','sbom-server.cdx.json','BUILD-INFO.json','PACKAGE-MANIFEST.json'}
HEX=re.compile(r'[a-f0-9]{64}')
REV=re.compile(r'[a-f0-9]{40}')
COMPONENT=re.compile(r'[A-Za-z0-9._+@() -]+')
DANGER=re.compile(r'(?i)^(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)')
BINARY_SUFFIX={'.exe','.dll','.lib','.a','.so','.obj','.o','.rlib','.rmeta','.pdb','.msi','.sys','.bin','.zip','.7z','.rar','.tar','.tgz','.gz','.bz2','.xz','.cab','.iso','.jar','.wasm','.class','.deb','.rpm'}
MAGICS=(b'PK\x03\x04',b'PK\x05\x06',b'PK\x07\x08',b'\x7fELF',b'!<arch>\n',b'!<thin>\n',b'\x1f\x8b\x08',b'\xfd7zXZ\x00',b'7z\xbc\xaf\x27\x1c',b'Rar!\x1a\x07',b'\x00asm')
LEGAL=re.compile(r'(?i)^(?:LICENSE|LICENCE|COPYING|NOTICE|PATENTS|AUTHORS|COPYRIGHT|README\.ijg|README\.chromium|THANKS)(?:$|[._-])')
UNREVIEWED_CODEC_LIB=re.compile(r"(?i)(?<![a-z0-9])(?:lib)?(?:fdk[-_]?aac|faad2?|faac|x264|x265|de265|hevcdecoder|aacdecoder)(?![a-z0-9])")
INSPECTORS={'llvm-ar.exe':'ac241b193d1954102c9282caa1fb0f2faf0331c6b3d137bc704a04b0f8763e76','llvm-nm.exe':'bda095ade0b513bdf1c60f2fba85036c98f0b72c025531061931864f4213ff7a'}
FINAL_FEATURES='stable-client,voice-vp8-only'
ALLOWED_FEATURES={'voice-vp8-only',FINAL_FEATURES}
KNOWN_DECISIONS={'rust-from-variants-obligations-resolved','g722-cmu-rights','native-codec-patent-and-distribution-policy','msvc-llvm-static-runtime-terms','generated-and-embedded-material-completeness','actual-media-and-privacy-acceptance'}
# No permitted G.722 rights reference or legal signoff is built into this branch.
# A reviewed legal decision must be a separate exact-candidate record, not a string toggle.


def require(condition,reason):
    if not condition: raise ValueError(reason)


def sha_bytes(raw):return hashlib.sha256(raw).hexdigest()
def sha_file(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()


def no_duplicates(pairs):
    result={}
    for key,value in pairs:
        require(key not in result,'duplicate JSON key '+key);result[key]=value
    return result


def read_json(path):return json.loads(Path(path).read_text(encoding='utf-8-sig'),object_pairs_hook=no_duplicates)
def write_json(path,value):
    with path.open('x',encoding='utf-8',newline='\n') as f:json.dump(value,f,indent=2,sort_keys=True);f.write('\n')


def safe_relative(name):
    p=PurePosixPath(name)
    require(isinstance(name,str) and not p.is_absolute() and p.as_posix()==name and len(p.parts)>0 and '\\' not in name,'unsafe relative path: '+str(name))
    require(all(x not in ('.','..') and not x.startswith('.') and not x.endswith((' ','.')) and COMPONENT.fullmatch(x) and not DANGER.match(x) for x in p.parts),'unsafe component path: '+name)
    return p


def regular(root,name):
    p=safe_relative(name);root=Path(root).resolve();path=root
    for part in p.parts:
        path=path/part
        require(not path.is_symlink() and not getattr(path,'is_junction',lambda:False)(),'link/reparse point: '+name)
    require(path.is_file() and path.resolve().is_relative_to(root) and stat.S_ISREG(path.stat().st_mode),'missing/nonregular: '+name)
    return path


def verified_gn_path(evidence_dir,supplied,expected=None):
    """Only the runner's fixed evidence file, never a caller-selected substitute."""
    path=regular(evidence_dir,'gn-default.json')
    require(Path(supplied)==path,'GN JSON must be exact build evidence path')
    require(0<path.stat().st_size<=64*1024*1024,'GN JSON bytes outside review bound')
    if expected is not None:require(file_record(path)==expected,'GN JSON changed after independent re-query')
    return path


def gn_repeat_args(evidence_dir,supplied,evidence):
    require('gn-json' in evidence,'independent GN re-query/source closure not verified')
    return ['--gn-json',verified_gn_path(evidence_dir,supplied,evidence['gn-json'])]


def headings(reference):return {name for name,c in reference['components'].items() if any(f['generator_primary'] for f in c['files'])}
def notice_headings(text):
    found=re.findall(r'^# ([A-Za-z0-9_.+-]+)[ \t]*$',text,re.M)
    require(found and len(found)==len(set(found)),'missing/duplicate generated notice headings');return found


def render_generated(primary):
    sequence=sorted(primary)
    if 'webrtc' in primary:sequence.remove('webrtc');sequence.insert(0,'webrtc')
    return ''.join('# '+name+'\n```\n'+''.join(escape(raw.decode('utf-8').replace('\r\n','\n'),quote=True)+'\n' for raw in primary[name])+'```\n\n' for name in sequence)


def gn_label(text):
    require(isinstance(text,str) and text.startswith('//') and '..' not in PurePosixPath(text[2:].split('(')[0]).parts and '\\' not in text and '\n' not in text,'invalid GN label');return text


def gn_source(text):
    require(isinstance(text,str) and text.startswith('//'),'unexpected non-source-root GN path')
    safe_relative(text[2:]);return text


def label_component(label):
    # Strip toolchain suffix, not a separate library target.
    raw=label.split('(',1)[0].split(':',1)[0]
    match=re.search(r'(?:^|/)third_party/([^/]+)',raw)
    return match.group(1) if match else None


def gn_inventory(data):
    require(isinstance(data,dict) and '//:default' in data,'GN JSON missing actual default production root')
    pending=['//:default'];visited=set();sources=set();components=set()
    while pending:
        label=gn_label(pending.pop())
        if label in visited:continue
        require(label in data,'GN JSON incomplete dependency closure: '+label)
        visited.add(label);row=data[label];component=label_component(label)
        if component:components.add(component)
        require(isinstance(row,dict) and isinstance(row.get('deps',[]),list) and isinstance(row.get('sources',[]),list),'malformed GN target description')
        for dep in row.get('deps',[]):pending.append(gn_label(dep))
        for path in row.get('sources',[]):sources.add(gn_source(path))
    return visited,sources,components


def command_bytes(args,cwd=None):
    return subprocess.check_output(list(map(str,args)),cwd=cwd,stderr=subprocess.PIPE,timeout=240)


def verified_inspector(name):
    require(sys.platform=='win32' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted','inspector host refused')
    base=Path(os.environ['ProgramFiles'])/'LLVM/bin'
    executable=regular(base,name);require(sha_file(executable)==INSPECTORS[name],'unreviewed LLVM inspector bytes: '+name)
    ver=command_bytes([executable,'--version']).decode('utf-8-sig');require(re.search(r'(?i)\bLLVM version 20\.1\.8\b',ver),'unreviewed LLVM inspector version: '+name)
    return executable


def checkout_identity(root,cache):
    root=root.resolve()
    if root not in cache:
        top=Path(command_bytes(['git','-C',root,'rev-parse','--show-toplevel']).decode().strip()).resolve()
        require(top==root,'unexpected nested source repository: '+str(root))
        rev=command_bytes(['git','-C',root,'rev-parse','HEAD']).decode().strip();require(REV.fullmatch(rev),'invalid source revision');cache[root]=rev
    return cache[root]


def copy_bytes(dest,name,raw):
    target=dest/safe_relative(name);target.parent.mkdir(parents=True,exist_ok=True)
    with target.open('xb') as f:f.write(raw)
    return {'path':name,'sha256':sha_bytes(raw),'size':len(raw)}


def canonical_json_sha(value):return sha_bytes(json.dumps(value,sort_keys=True,separators=(',',':')).encode())


def independent_native_reference(base,delta,prior,*,delta_sha,prior_sha,record_commit,source_commit,run_id,run_attempt,patch_sha):
    """Strict narrow reference-only review. Not a package approval or auth check.
    Caller rendezvous authenticates separately owner-reviewed immutable source record.
    No arbitrary new component, original license pin, source revision or waiver.
    """
    keys={'schema','status','reviewer','review_record','source_commit','run_id','run_attempt','initial_inventory_sha256','base_reference_sha256','removed_components','no_g722_patch_sha256','graphs','generated_notice_headings','generated_license_sha256','gn_target_source_inventory_sha256','native_notices_canonical_sha256','sdk_archive','executables'}
    require(set(delta)==keys and delta['schema']==1 and delta['status']=='independently-reviewed-native-reference-delta','missing strict separately reviewed native reference delta')
    require(REV.fullmatch(record_commit) and HEX.fullmatch(delta_sha) and HEX.fullmatch(prior_sha) and delta['reviewer'] and delta['review_record'],'immutable independent reviewer record identity missing')
    require(regex_digit(run_id) and regex_digit(run_attempt) and delta['run_id']==run_id and delta['run_attempt']==run_attempt and delta['source_commit']==source_commit and prior.get('checkout')==source_commit,'native reference review belongs to different build/source')
    require(prior.get('status')=='DIAGNOSTIC-NOT-APPROVED','independent reference delta must bind original diagnostic inventory, not another approved/rebuilt artifact')
    require(prior.get('hosted_run')=={'run_id':run_id,'run_attempt':run_attempt} and delta['initial_inventory_sha256']==prior_sha,'initial private receipt does not match independent review')
    require(delta['base_reference_sha256']==sha_file(REFERENCE),'native reference delta base changed')
    require(delta['removed_components']==['g722'] and delta['no_g722_patch_sha256']==NO_G722_PATCH_SHA==patch_sha,'only exact reviewed source removal of G.722 is permitted')
    expected=headings(base)-{'g722'};require(set(delta['generated_notice_headings'])==expected and len(delta['generated_notice_headings'])==len(expected) and delta['generated_notice_headings']==prior.get('generated_notice_headings'),'unexpected new/missing generated native component')
    require(set(delta['graphs'])==set(base['observed_graphs']) and delta['graphs']==prior.get('actual_graphs'),'reviewed raw GN production graph differs from first actual inspection')
    for key,row in delta['graphs'].items():require(set(row)=={'sha256','targets'} and HEX.fullmatch(row['sha256']) and 0<row['targets']<base['observed_graphs'][key]['targets'],'unexpected graph change or no actual target removal: '+key)
    require(delta['generated_license_sha256']==prior['evidence']['sdk/LICENSE.md']['sha256'] and HEX.fullmatch(delta['generated_license_sha256']),'generated native notice bytes differ from first receipt')
    require(delta['gn_target_source_inventory_sha256']==prior.get('gn_target_source_inventory_sha256') and HEX.fullmatch(delta['gn_target_source_inventory_sha256']),'actual full GN target/source map differs')
    require(delta['native_notices_canonical_sha256']==canonical_json_sha(prior['native_notices']),'actual original source legal material differs')
    require(delta['sdk_archive']==prior['evidence']['sdk/lib/webrtc.lib'] and delta['executables']==prior.get('executables') and set(delta['executables'])==EXES and all(HEX.fullmatch(v.get('sha256','')) and v.get('size',0)>0 for v in delta['executables'].values()),'reviewed SDK or exact executable bytes differ from first receipt')
    # The only allowed scope derivation is explicit G.722 removal. Raw original
    # source legal pins remain byte-identical; unknown components cannot enter.
    revised=json.loads(json.dumps(base));del revised['components']['g722'];revised['observed_graphs']=delta['graphs'];revised['observed_sdk_license_sha256']=delta['generated_license_sha256']
    return revised


def regex_digit(value):return isinstance(value,str) and re.fullmatch(r'[0-9]+',value) is not None


def scan_native(reference,src,wrapper,sdk,out):
    primary={};notices=[];roots={};cache={};hard=[]
    generated=regular(sdk,'LICENSE.md').read_bytes();text=generated.decode('utf-8-sig').replace('\r\n','\n');found=notice_headings(text)
    if set(found)!=headings(reference):hard.append('generated SDK notice component set changed; review actual new graph (no silent allowance)')
    for name,c in sorted(reference['components'].items()):
        if name not in found and name!='livekit-build-wrapper':continue
        for entry in c['files']:
            repo_base=wrapper if entry['root']=='wrapper' else src
            checkout=repo_base/entry['checkout'];record={'component':name,**entry}
            try:
                require(checkout_identity(checkout,cache)==entry['revision'],'pinned checkout revision mismatch: '+name)
                path=regular(checkout,entry['path']);raw=path.read_bytes()
                require(sha_bytes(raw)==entry['sha256'],'original raw notice mismatch: '+name+'/'+entry['path'])
                require(command_bytes(['git','-C',checkout,'show','HEAD:'+entry['path']])==raw,'not original tracked legal bytes: '+entry['path'])
                # Preserve disambiguated exact original checkout path, including nested NOTICE/PATENTS.
                rel='third-party/native/'+name+'/'+entry['root']+'/'+(entry['checkout']+'/' if entry['checkout'] else '')+entry['path']
                record.update(copy_bytes(out,rel,raw));notices.append(record)
                if entry['generator_primary']:primary.setdefault(name,[]).append(raw)
                roots.setdefault(name,set()).add((entry['root'],entry['checkout']))
            except (OSError,ValueError,subprocess.SubprocessError) as exc:hard.append(str(exc))
    if sha_bytes(generated)!=reference['observed_sdk_license_sha256']:hard.append('generated LICENSE actual bytes changed versus observed pinned run')
    if render_generated(primary)!=text:hard.append('native generated LICENSE differs from independently mapped original legal contents')
    notices.append({'component':'webrtc','source':'generated-by-pinned-upstream-build',**copy_bytes(out,'third-party/native/webrtc/generated/LICENSE.md',generated)})
    return notices,hard,found


def ordinary_reference_diagnostics(reference,actual,source_index):
    """Classify (do not clear) exactly the historical r2 no-G.722 reference deltas.

    Those same observed bytes from the failed run are diagnostic identities,
    not rights approval. A changed graph, incomplete source/notice construction,
    or even one unexplained blocker prevents an ordinary green result.
    """
    r2_graphs={'gn_default_deps.stdout':{'sha256':'625420d0997c03265dd547b8a0e7e3aed03a69f4ed1a7a9036bfb2f52587c6e7','targets':1237},'gn_webrtc_deps.stdout':{'sha256':'15e8561642f6096894eab639160d98b3fe96fd166f5165657b7c7ecb05877738','targets':1236}}
    generated=[(x.get('sha256'),x.get('size')) for x in actual.get('native_notices',[]) if x.get('component')=='webrtc' and x.get('source')=='generated-by-pinned-upstream-build']
    labels=source_index.get('labels',[]);paths=[x['path'] for x in source_index.get('sources',[])]
    found=actual.get('generated_notice_headings',[]);active=actual.get('active_third_party_targets',[])
    exact_delta=(actual.get('actual_graphs')==r2_graphs and set(reference['observed_graphs'])==set(r2_graphs) and all(0<row['targets']<reference['observed_graphs'][key]['targets'] for key,row in r2_graphs.items()) and len(found)==len(set(found)) and set(found)==headings(reference)-{'g722'} and 'g722' in headings(reference) and generated==[('02b3ab82192277d4f05725e6173badea7928c5f669a0b84d16d1557bee52cd10',104358)] and bool(active) and set(active)<=headings(reference)-{'g722'} and bool(labels) and bool(paths) and not any(re.search(r'(?i)g722',x) for x in labels+paths))
    # Known exact signs from scan_native/collect_native_graph; the collector's
    # independent rendered-notice mismatch, checkout/index/adjacency failures
    # and additional active components remain unexplained, hence blocking.
    categories={'production GN graph differs from observed exact reference: '+key:'legacy-graph:'+key for key in r2_graphs}
    categories.update({'generated SDK notice component set changed; review actual new graph (no silent allowance)':'legacy-component-set','generated LICENSE actual bytes changed versus observed pinned run':'legacy-generated-license'})
    blockers=actual['hard_blockers'];expected=[];unexpected=[]
    for reason in blockers:
        category=categories.get(reason) if exact_delta else None
        if category and category not in expected:expected.append(category)
        else:unexpected.append(sha_bytes(reason.encode()))
    return {'only_expected_reference_deltas':exact_delta and set(expected)==set(categories.values()) and not unexpected,'exact_r2_delta_facts':exact_delta,'expected':sorted(expected),'unexpected':unexpected}


def compiler_artifact_inventory(path):
    extern=set();workspace=set();artifacts=[]
    for line in path.read_text(encoding='utf-8-sig').splitlines():
        if not line.strip():continue
        item=json.loads(line,object_pairs_hook=no_duplicates)
        if item.get('reason')!='compiler-artifact':continue
        pid=item['package_id'];target=item['target'];kind=target['kind'];feature=sorted(item.get('features',[]))
        if pid.startswith(inventory.SOURCE+'#'):
            identity=pid.split('#',1)[1];require(re.fullmatch(r'[A-Za-z0-9_-]+@[A-Za-z0-9.+-]+',identity),'invalid registry artifact identity');extern.add(identity)
        elif pid.startswith('path+file:'):
            fragment=pid.split('#',1)[-1];identity=fragment if '@' in fragment else pid.rsplit('/',1)[-1].split('#',1)[0]+'@'+fragment;workspace.add(identity)
        else:raise ValueError('unreviewed compiler-artifact source '+pid.split(':',1)[0])
        artifacts.append({'id':identity,'kind':kind,'features':feature,'generated_or_host':any(k in {'custom-build','proc-macro'} for k in kind)})
    require(artifacts,'empty compiler-artifact inventory')
    return {'registry_ids':sorted(extern),'workspace_ids':sorted(workspace),'artifacts':sorted(artifacts,key=lambda row:(row['id'],row['kind'],row['features']))}


def runtime_map_objects(text):
    runtime=re.compile(r'(?i)^(?:libcmt(?:d)?|libcpmt(?:d)?|libvcruntime(?:d)?|libucrt(?:d)?|msvcrt(?:d)?|msvcprt(?:d)?|vcruntime\w*|ucrt\w*|clang_rt[.\w-]*)(?:\.lib)?$')
    rows=set()
    for line in text.splitlines():
        m=re.search(r'(?i)\b([a-z0-9_.-]+):([a-z0-9_.+-]+\.obj)\s*$',line)
        if m and runtime.fullmatch(m.group(1)):rows.add(m.groups())
    return [{'library_alias':lib,'member':member} for lib,member in sorted(rows)]


def checked_text(raw):
    require(b'\x00' not in raw and not raw.startswith(b'MZ') and not any(m in raw for m in MAGICS),'notice/document contains binary or archive signature')
    raw.decode('utf-8-sig');return raw


def package_path(name):
    p=safe_relative(name)
    if name in EXES or name in ROOT_TEXT:return p
    if len(p.parts)==5 and p.parts[:2]==("third-party","rust") and p.parts[2] in {"from_variants-1.0.2","from_variants_impl-1.0.2"} and p.parts[3]=="apache-election" and p.name in {"Cargo.toml.orig","Cargo.toml","cargo-vcs-info.json","evidence.json","Apache-2.0.txt"}:return p
    require(len(p.parts)>=3 and p.parts[0]=='third-party' and p.parts[1] in {'rust','rust-toolchain','native'},'unreviewed package root/file: '+name)
    require(p.suffix.lower() not in BINARY_SUFFIX,'forbidden package type: '+name)
    require(LEGAL.match(p.name) or p.suffix.lower() in {'.txt','.json','.html','.md','.toml'} or (p.parent.name.lower() in {'license','licenses'} and p.name in {'MIT','APACHE','CC0'}),'not a reviewed legal text type: '+name)
    return p


def file_record(path):return {'sha256':sha_file(path),'size':path.stat().st_size}


def exact_records(root, names):return {name:file_record(regular(root,name)) for name in sorted(names)}


def expected_scope_graph(features,project=None):
    if features==FINAL_FEATURES:
        return selected_sources.expected_graph(project)
    require(features=='voice-vp8-only','invalid expected graph feature scope')
    return derive_expected_graph(project)


def compiled_features(role,features,observed):
    require(role in ('desktop','server') and features in ALLOWED_FEATURES,'unexpected compiled Rust scope')
    expected=({'voice','voice-vp8-only','gpui-shell','portable-provenance','stable-client','isolated-media-evidence'}
              if features==FINAL_FEATURES else {'voice','voice-vp8-only'}) if role=='desktop' else {'sfu-gateway'}
    require(set(observed)==expected,'wrong actual executable compiled features: '+role)


def verify_review(actual,review,expected_graph,actual_sha):
    require(review.get('status')=='independently-reviewed-exact-candidate' and review.get('inventory_sha256')==actual_sha,'no independent exact-candidate review lock')
    require(bool(review.get('reviewer')) and bool(review.get('review_record')),'missing independent reviewer/reference')
    require(not actual['hard_blockers'],'hard technical/completeness blockers: '+str(actual['hard_blockers']))
    require(set(actual.get('executables',{}))==EXES and all(HEX.fullmatch(v.get('sha256','')) and v.get('size',0)>0 for v in actual['executables'].values()),'actual exact two executables missing')
    require(actual.get('runtime_acceptance',{}).get('executables')==actual['executables'],'same-byte runtime evidence missing')
    require(actual.get('host')==TARGET and actual.get('target')==TARGET and actual.get('features') in ALLOWED_FEATURES and actual.get('rustflags')=='-C target-feature=+crt-static','not a clean actual Windows native scope')
    require(actual.get('checkout')==review.get('checkout') and REV.fullmatch(actual['checkout']),'review checkout does not match actual candidate')
    require(review.get('evidence')==actual.get('evidence'),'exact sealed build evidence differs from independent review')
    require(review.get('native_reference_review')==actual.get('native_reference_review'),'separate exact native reference review identity differs')
    require(review.get('reviewed_dlls')==actual.get('dlls') and set(actual.get('dlls',{}))=={'desktop','server'},'exact separate OS DLL import list does not match independent review')
    require(review.get('native_notices')==actual.get('native_notices'),'native original legal source manifest differs from independent review')
    require(review.get('gn_target_source_inventory_sha256')==actual.get('gn_target_source_inventory_sha256'),'review does not bind complete actual GN source inventory')
    required=set(actual.get('review_decisions',[]));require(KNOWN_DECISIONS<=required,'policy decisions missing from actual candidate')
    if actual['features']==FINAL_FEATURES:require({'hexf-parse-cc0-declaration','renderer-binding-source-lineage-and-system-runtime','gpui-d3d11-same-pe-shaders-and-compiler-rights','gpui-original-apache-and-verified-modifications'}<=required,'renderer license/provenance decisions missing')
    if actual.get('source_stage_provenance_sha256'):require('participant-gain-bridge-original-source-and-modifications' in required and review.get('source_stage_provenance_sha256')==actual['source_stage_provenance_sha256'],'modified upstream stage decision/proof missing')
    if actual['features']==FINAL_FEATURES:
        require(actual['rust_inventory'].get('scope')==selected_sources.ACTUAL_SCOPE and not actual['rust_inventory'].get('blockers') and
                isinstance(actual.get('source_stage_provenance_sha256'),str) and HEX.fullmatch(actual['source_stage_provenance_sha256']) and
                actual.get('evidence',{}).get('stage-provenance',{}).get('sha256')==actual['source_stage_provenance_sha256'] and
                all(HEX.fullmatch(actual['evidence'].get(k,{}).get('sha256','')) for k in ('original-two-media-source-proof','modified-renderer-source-proof')),
                'missing exact selected three-source inventory or both independently reconstructed intermediates')
    decisions=review.get('decisions',{});require(set(decisions)==required,'explicit legal/patent/runtime decision set differs')
    for name,row in decisions.items():
        require(row.get('status')=='resolved-with-evidence' and HEX.fullmatch(row.get('evidence_sha256','')) and isinstance(row.get('rationale'),str) and len(row['rationale'].strip())>=40,'unresolved or unsupported decision: '+name)
    require(expected_graph==expected_scope_graph(actual['features']),'expected graph must equal the independent checkout-pinned derivation, not Windows-produced metadata')
    component_names=set(actual['generated_notice_headings'])|{'livekit-build-wrapper','msvc-llvm-static-runtime'}|{'source-adjacent:'+x for x in actual.get('additional_notice_review_required',[])}
    dispositions=review.get('component_dispositions',{});require(set(dispositions)==component_names,'missing exact reviewed native component/source-adjacent disposition')
    for name,row in dispositions.items():
        require(row.get('relationship') in {'linked','generated','build-only','source-adjacent-not-linked','system-runtime'} and isinstance(row.get('license'),str) and row['license'].strip() and not re.search(r'(?i)\b(?:A?GPL|LGPL|MPL|NonCommercial|CommonsClause|proprietary)\b',row['license']) and isinstance(row.get('obligations'),str) and row['obligations'].strip() and HEX.fullmatch(row.get('evidence_sha256','')),'native component still unreviewed or copyleft/proprietary: '+name)
    fields=('packages','workspace','patched_packages','cargo_lock_sha256','rust_commit','feature','target')
    require(all(actual['rust_inventory'].get(f)==expected_graph.get(f) for f in fields),'actual Windows normal/build Cargo source/features/notice graph differs from independent expected graph')
    require(review.get('expected_cargo_graph_sha256')==sha_bytes(json.dumps(expected_graph,sort_keys=True,separators=(',',':')).encode()),'independent expected graph not bound')
    require(actual['rust_inventory'].get('host')==TARGET,'non-Windows Cargo graph')
    # Macro exception is never silently accepted. The only diagnostic blockers
    # permitted after factual independent decision are these two exact packages.
    expected_macro={('from_variants','missing root or pinned inherited license'),('from_variants_impl','missing root or pinned inherited license')}
    remaining={(b.get('package'),b.get('reason')) for b in actual['rust_inventory'].get('blockers',[])}
    require(remaining<=expected_macro,'another Rust audit blocker persists')
    if remaining:require(remaining==expected_macro and actual['features']!='stable-client,voice-vp8-only','external legacy macro still present in final stable candidate')
    return True


def crate_notice_files(crate):
    # The original archive scanner AND the font-asset checker deliberately reference
    # one identical upstream MIT file. Neither category may replace different bytes.
    a=crate['archive_notices'];b=crate['embedded_notices'];same=a.keys()&b.keys()
    for name in same:
        require((crate['name'],crate['version'],name,a[name],b[name])==
                ('epaint_default_fonts','0.31.1','fonts/emoji-icon-font-mit-license.txt',
                 'b9d2c1d909aa149996fd4c91dcb92b2362a04431640c1d200959da94caf8cde1',
                 'b9d2c1d909aa149996fd4c91dcb92b2362a04431640c1d200959da94caf8cde1'),
                'overlapping original/embedded notice is unknown or has conflicting bytes')
    return {**a,**b}


def package_required_hashes(actual):
    hashes={name:v['sha256'] for name,v in actual['executables'].items()}
    for row in actual['native_notices']+actual['rust_toolchain_notices']+actual['native_toolchain_notices']:
        require(row['path'] not in hashes,'duplicate reviewed notice path');hashes[row['path']]=row['sha256']
    for crate in actual['rust_inventory']['packages']+actual['rust_inventory'].get('patched_packages',[]):
        prefix='third-party/rust/'+crate['name']+'-'+crate['version']+'/'
        for path,digest in crate_notice_files(crate).items():
            require(prefix+path not in hashes,'duplicate crate legal text path');hashes[prefix+path]=digest
        for row in crate['inherited_notices']:
            path=prefix+'upstream/'+row['revision']+'/'+row['upstream_path'];require(path not in hashes,'duplicate inherited notice');hashes[path]=row['sha256']
    # Exact proposed election material: package original manifests and attribution,
    # original VCS record (named without leading dot in public package), ASF text,
    # complete source-tree evidence. A review decision is still mandatory above.
    root=HERE/'notice-sources/from-variants-apache-candidate'
    for name in ('from_variants','from_variants_impl'):
        if name not in {p['name'] for p in actual['rust_inventory']['packages']}:continue
        prefix='third-party/rust/'+name+'-1.0.2/apache-election/'
        for public,source in [('Cargo.toml',root/name/'Cargo.toml'),('Cargo.toml.orig',root/name/'Cargo.toml.orig'),('cargo-vcs-info.json',root/name/'.cargo_vcs_info.json'),('evidence.json',root/'evidence.json'),('Apache-2.0.txt',root/'Apache-2.0.txt')]:
            hashes[prefix+public]=sha_file(source)
    return hashes


def cargo_purl(identity):
    name,version=identity.rsplit('@',1);return 'pkg:cargo/'+quote(name,safe='')+'@'+quote(version,safe='')


def verify_stage_binding(stage,actual,review,review_support):
    files=review['package_files'];required=package_required_hashes(actual)
    require(set(files)==set(required)|ROOT_TEXT,'package extra/missing actual legal/EXE files; no arbitrary review-supplied payloads')
    for name,digest in required.items():require(files[name]['sha256']==digest,'package not bound to actual build/notice: '+name)
    # Every explicit independent decision resolves to real private review evidence
    # bytes. This does not turn the machine into a legal authority.
    for name,decision in list(review['decisions'].items())+list(review['component_dispositions'].items()):
        path=regular(review_support,decision['evidence_file']);require(sha_file(path)==decision['evidence_sha256'],'independent decision evidence file mismatch: '+name)
    manifest=read_json(regular(stage,'PACKAGE-MANIFEST.json'))
    require(manifest=={'schema':1,'files':{k:v for k,v in files.items() if k!='PACKAGE-MANIFEST.json'}},'public package manifest differs from exact independently reviewed files')
    info=read_json(regular(stage,'BUILD-INFO.json'))
    require(info.get('checkout')==actual['checkout'] and info.get('executables')==actual['executables'] and info.get('sdk_archive')==actual['evidence']['sdk/lib/webrtc.lib'] and info.get('inventory_sha256')==review['inventory_sha256'] and info.get('source_stage_provenance_sha256')==actual.get('source_stage_provenance_sha256'),'build-info not bound to candidate')
    components=read_json(regular(stage,'native-components.json'))
    require(components.get('native_notices')==actual['native_notices'] and components.get('gn_target_source_inventory_sha256')==actual['gn_target_source_inventory_sha256'] and components.get('active_third_party_targets')==actual['active_third_party_targets'] and components.get('reviewed_components')=={name:{k:row[k] for k in ('relationship','license','obligations')} for name,row in review['component_dispositions'].items()} and components.get('patched_upstream_sources',[])==actual['rust_inventory'].get('patched_packages',[]),'native component manifest does not describe actual candidate')
    for role in ('desktop','server'):
        sbom=read_json(regular(stage,'sbom-'+role+'.cdx.json'));exe=actual['executables']['relayhush-'+role+'.exe']
        require(sbom.get('bomFormat')=='CycloneDX' and sbom.get('specVersion') in ('1.5','1.6','1.7'),'unsupported/absent actual per-binary SBOM')
        top=sbom['metadata']['component'];require(any(h.get('alg')=='SHA-256' and h.get('content')==exe['sha256'] for h in top['hashes']),'SBOM exact binary identity missing')
        rows=sbom['components'];purls={r.get('purl') for r in rows};required_cargo={cargo_purl(x) for x in actual[role+'_artifacts']['registry_ids']}
        require(required_cargo<=purls,'SBOM missing actual Cargo compiler-artifact identities')
        ids={r.get('bom-ref') for r in rows};patched_ids={p['name']+'@'+p['version'] for p in actual['rust_inventory'].get('patched_packages',[])}
        require({'patched-upstream:'+x for x in patched_ids&set(actual[role+'_artifacts']['workspace_ids'])}<=ids,'SBOM missing actual path-patched upstream identities')
        if role=='desktop':require({'native:'+x for x in actual['generated_notice_headings']}<=ids,'desktop SBOM missing actual native component references')
        else:require('native:webrtc' not in ids,'server SBOM improperly includes native voice SDK')


def verify_pack(stage, reviewed_files, output=None):
    # Closed exact manifest. The only binaries even eligible are two exact fresh
    # PE EXEs; all other staged members must be UTF-8 notice/JSON/doc text.
    require(set(EXES|ROOT_TEXT)<=set(reviewed_files),'incomplete approved package')
    names=set();folded=set()
    for path in stage.rglob('*'):
        rel=path.relative_to(stage).as_posix();require(not path.is_symlink() and not getattr(path,'is_junction',lambda:False)(),'package link/reparse point')
        if path.is_dir():continue
        package_path(rel);require(rel.casefold() not in folded,'case-colliding package entry');folded.add(rel.casefold());names.add(rel)
        require(file_record(path)==reviewed_files.get(rel),'package file differs from reviewed exact manifest: '+rel)
        raw=path.read_bytes()
        if rel in EXES:
            require(len(raw)>88 and raw[:2]==b'MZ','not a PE executable');offset=int.from_bytes(raw[60:64],'little');require(raw[offset:offset+6]==b'PE\x00\x00\x64\x86','not Windows x64 PE')
        else:checked_text(raw)
    require(names==set(reviewed_files),'missing/unexpected package member')
    if output:
        require(not output.exists() and not output.resolve().is_relative_to(stage.resolve()),'output not fresh/inside candidate stage')
        with zipfile.ZipFile(output,'x',compression=zipfile.ZIP_DEFLATED) as z:
            for name in sorted(names):z.write(regular(stage,name),name)
        with zipfile.ZipFile(output) as z:
            require(len(z.infolist())==len(names) and set(z.namelist())==names,'final ZIP manifest drift')
            for name in names:require(sha_bytes(z.read(name))==reviewed_files[name]['sha256'],'ZIP bytes changed: '+name)
        print('PRIVATE_CANDIDATE_ZIP_CHECKED',sha_file(output),len(names),'files; not authorization/publication')


def public_component_dispositions(actual,dispositions):
    expected=set(actual['generated_notice_headings'])|{'livekit-build-wrapper','msvc-llvm-static-runtime'}|{'source-adjacent:'+x for x in actual.get('additional_notice_review_required',[])}
    require(set(dispositions)==expected,'public proposed component disposition set differs from actual source/notice scope')
    for name,row in dispositions.items():
        require(set(row)=={'relationship','license','obligations'} and row['relationship'] in {'linked','generated','build-only','source-adjacent-not-linked','system-runtime'} and isinstance(row['license'],str) and row['license'].strip() and isinstance(row['obligations'],str) and row['obligations'].strip() and not re.search(r'(?i)\b(?:A?GPL|LGPL|MPL|NonCommercial|CommonsClause|proprietary)\b',row['license']),'incomplete/unapproved public component license scope: '+name)
    return dispositions


def build_sbom(actual,role,component_map):
    """Fact-based candidate component inventory, explicit compiler-scope limits.
    No invented runtime linkage or legal review; final independent disposition remains required.
    """
    exe=actual['executables']['relayhush-'+role+'.exe'];traces=actual[role+'_artifacts']['artifacts'];rows=[];packages={p['name']+'@'+p['version']:p for p in actual['rust_inventory']['packages']}
    for identity in actual[role+'_artifacts']['registry_ids']:
        p=packages[identity];roles=sorted({kind for x in traces if x['id']==identity for kind in x['kind']})
        rows.append({'type':'library','bom-ref':'cargo:'+identity,'name':p['name'],'version':p['version'],'purl':cargo_purl(identity),'hashes':[{'alg':'SHA-256','content':p['checksum']}],'licenses':[{'license':{'name':p['license'] or 'UNREVIEWED'}}],'properties':[{'name':'relayhush:hash-kind','value':'original registry source archive SHA-256, not linked object hash'},{'name':'relayhush:compiler-artifact-kinds','value':','.join(roles)},{'name':'relayhush:scope','value':'actual compiler artifact including host/build/generated; map review determines linkage'}]})
    work={p['name']+'@'+p['version']:p for p in actual['rust_inventory']['workspace']};patched={p['name']+'@'+p['version']:p for p in actual['rust_inventory'].get('patched_packages',[])}
    for identity in actual[role+'_artifacts']['workspace_ids']:
        if identity in patched:
            p=patched[identity];rows.append({'type':'library','bom-ref':'patched-upstream:'+identity,'name':p['name'],'version':p['version'],'purl':cargo_purl(identity),'hashes':[{'alg':'SHA-256','content':p['checksum']}],'licenses':[{'license':{'name':p['license']}}],'properties':[{'name':'relayhush:source','value':'actual path-patched original upstream registry archive; NOT unchanged registry artifact or first-party MIT'},{'name':'relayhush:original-archive-sha256','value':p['checksum']},{'name':'relayhush:patched-source-tree-sha256','value':p['patched_files_sha256']},{'name':'relayhush:reviewed-patch-manifest-sha256','value':p['patch_manifest_sha256']}]});continue
        require(identity in work,'unexpected compiled workspace identity: '+identity);p=work[identity]
        rows.append({'type':'library','bom-ref':'workspace:'+identity,'name':p['name'],'version':p['version'],'licenses':[{'license':{'name':'MIT' if p['name']=='from_variants' or p['name'].startswith('relayhush-') else 'requires separate patched-source review'}}],'properties':[{'name':'relayhush:source-project','value':actual['checkout']},{'name':'relayhush:scope','value':'first-party or independently reviewed patched-source compiler artifact'}]})
    if role=='desktop':
        for name in sorted(set(actual['generated_notice_headings'])|{'livekit-build-wrapper','msvc-llvm-static-runtime'}):
            info=component_map[name];rows.append({'type':'library','bom-ref':'native:'+name,'name':name,'licenses':[{'license':{'name':info['license']}}],'properties':[{'name':'relayhush:source-relationship','value':info['relationship']},{'name':'relayhush:notice-obligations','value':info['obligations']}]})
    version=next(p['version'] for p in work.values() if p['name']=='relayhush-'+role)
    return {'bomFormat':'CycloneDX','specVersion':'1.6','version':1,'metadata':{'component':{'type':'application','name':'relayhush-'+role,'version':version,'bom-ref':'relayhush-'+role,'hashes':[{'alg':'SHA-256','content':exe['sha256']}]},'properties':[{'name':'relayhush:scope','value':'observed actual compiler/build/source component inventory; independent link and license review still required'}]},'components':rows}


def prepare_private_stage(project,root,inventory_path,disposition_path,stage,emit=False,source_project=None,stage_provenance=None):
    actual=read_json(inventory_path);review_root=inventory_path.parent.resolve();root=root.resolve();project=project.resolve();stage=stage.resolve();source=source_project.resolve() if source_project else project
    require(bool(source_project)==bool(stage_provenance),'source-project and stage-provenance must be supplied together')
    if actual.get('features')==FINAL_FEATURES:
        require(source_project and stage_provenance,'final stage requires independent actual three-source selection')
        proof=selected_sources.collector_proof(source,project,stage_provenance.absolute())
        require(proof['stage_provenance_sha256']==actual.get('source_stage_provenance_sha256'),'final selected source changed before private packaging')
    elif stage_provenance:
        proof=staged_bridge.verify_stage(source,project,stage_provenance.resolve());require(proof['stage_provenance_sha256']==actual.get('source_stage_provenance_sha256'),'actual reviewed stage provenance changed before packaging')
    else:require(not actual.get('source_stage_provenance_sha256'),'required actual patched source stage proof missing')
    require(not stage.exists() and not stage.is_relative_to(project) and not stage.is_relative_to(source),'new private external stage required')
    require(not actual['hard_blockers'],'candidate still has hard source/graph/runtime evidence blockers: '+str(actual['hard_blockers']))
    require(checkout_identity(source,{})==actual['checkout'] and actual.get('host')==TARGET and actual.get('target')==TARGET and actual.get('features') in ALLOWED_FEATURES,'stage source identity/scope changed')
    expected=expected_scope_graph(actual['features'],project);fields=('packages','workspace','patched_packages','cargo_lock_sha256','rust_commit','feature','target')
    require(all(actual['rust_inventory'].get(k)==expected.get(k) for k in fields),'candidate actual Cargo scope differs from independently derived expected')
    dispositions=public_component_dispositions(actual,read_json(disposition_path))
    require(set(actual['executables'])==EXES and actual.get('runtime_acceptance',{}).get('executables')==actual['executables'],'same-byte runtime/EXEs missing')
    required=package_required_hashes(actual);stage.mkdir(parents=True)
    try:
        for name,digest in sorted(required.items()):
            if name in EXES:
                relative=('cargo-target/' if name=='relayhush-desktop.exe' else 'server-cargo-target/')+TARGET+'/release/'+name;origin=regular(root,relative)
            elif name.startswith('third-party/rust/'):
                rel=name.removeprefix('third-party/');origin=regular(review_root/'rust-diagnostic',rel) if '/apache-election/' not in rel else None
                if origin is None:
                    root_notice=HERE/'notice-sources/from-variants-apache-candidate';slug=name.split('/')[2].removesuffix('-1.0.2');leaf=name.rsplit('/',1)[1]
                    origin=root_notice/('Apache-2.0.txt' if leaf=='Apache-2.0.txt' else 'evidence.json' if leaf=='evidence.json' else Path(slug)/('.cargo_vcs_info.json' if leaf=='cargo-vcs-info.json' else leaf))
            else:origin=regular(review_root/'notice-material',name)
            raw=origin.read_bytes();require(sha_bytes(raw)==digest,'stage source differs from actual reviewed material '+name);copy_bytes(stage,name,raw)
        for src,name in [('LICENSE','LICENSE'),('docs/WINDOWS-NATIVE-PREVIEW.md','WINDOWS-NATIVE-PREVIEW.md')]:copy_bytes(stage,name,checked_text(regular(source,src).read_bytes()))
        write_json(stage/'native-components.json',{'native_notices':actual['native_notices'],'gn_target_source_inventory_sha256':actual['gn_target_source_inventory_sha256'],'active_third_party_targets':actual['active_third_party_targets'],'reviewed_components':dispositions,'patched_upstream_sources':actual['rust_inventory'].get('patched_packages',[])})
        for role in ('desktop','server'):write_json(stage/('sbom-'+role+'.cdx.json'),build_sbom(actual,role,dispositions))
        write_json(stage/'BUILD-INFO.json',{'checkout':actual['checkout'],'features':actual['features'],'executables':actual['executables'],'sdk_archive':actual['evidence']['sdk/lib/webrtc.lib'],'inventory_sha256':sha_file(inventory_path),'source_stage_provenance_sha256':actual.get('source_stage_provenance_sha256'),'scope':'private candidate stage; no legal review or publication approval implied'})
        records={path.relative_to(stage).as_posix():file_record(path) for path in stage.rglob('*') if path.is_file()}
        write_json(stage/'PACKAGE-MANIFEST.json',{'schema':1,'files':records});records['PACKAGE-MANIFEST.json']=file_record(stage/'PACKAGE-MANIFEST.json')
        verify_pack(stage,records)
    except BaseException:
        shutil.rmtree(stage,ignore_errors=True);raise
    print('PRIVATE_CANDIDATE_STAGE_ONLY',len(records),'files; no ZIP, approval, activation or publication')
    if emit:
        require(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted','package review manifest export only on hosted runner')
        require(len(records)<15000,'unexpectedly excessive review manifest')
        for name,row in sorted(records.items()):print('NATIVE_REVIEW_PACKAGE_FILE',json.dumps({'path':name,**row},sort_keys=True),flush=True)
    return records


def main():
    p=argparse.ArgumentParser(description=__doc__);sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('collect');a.add_argument('--project',type=Path,required=True);a.add_argument('--build-root',type=Path,required=True);a.add_argument('--output',type=Path,required=True);a.add_argument('--gn-json',type=Path,required=True);a.add_argument('--features',choices=sorted(ALLOWED_FEATURES),default='voice-vp8-only');a.add_argument('--source-project',type=Path);a.add_argument('--stage-provenance',type=Path);a.add_argument('--native-reference-review',type=Path);a.add_argument('--native-reference-review-sha256');a.add_argument('--native-reference-review-record-commit');a.add_argument('--prior-inventory',type=Path);a.add_argument('--emit-public-source-summary',action='store_true',help='emit bounded public-source path/revision/hash evidence only, not binary or raw file data')
    b=sub.add_parser('verify-private-package');b.add_argument('--stage',type=Path,required=True);b.add_argument('--inventory',type=Path,required=True);b.add_argument('--review',type=Path,required=True);b.add_argument('--expected-graph',type=Path,required=True);b.add_argument('--review-support',type=Path,required=True);b.add_argument('--zip',type=Path,help='explicit local private candidate output; no upload')
    c=sub.add_parser('prepare-private-stage');c.add_argument('--project',type=Path,required=True);c.add_argument('--build-root',type=Path,required=True);c.add_argument('--inventory',type=Path,required=True);c.add_argument('--component-dispositions',type=Path,required=True);c.add_argument('--stage',type=Path,required=True);c.add_argument('--emit-package-manifest',action='store_true');c.add_argument('--source-project',type=Path);c.add_argument('--stage-provenance',type=Path)
    args=p.parse_args()
    if args.command=='prepare-private-stage':prepare_private_stage(args.project,args.build_root,args.inventory,args.component_dispositions,args.stage,args.emit_package_manifest,args.source_project,args.stage_provenance);return 0
    if args.command=='collect':return collect(args.project.resolve(),args.build_root.resolve(),args.output.resolve(),args.gn_json.resolve(),args.emit_public_source_summary,args.features,args.source_project,args.stage_provenance,args.native_reference_review,args.native_reference_review_sha256,args.native_reference_review_record_commit,args.prior_inventory)
    else:
        actual=read_json(args.inventory);review=read_json(args.review);verify_review(actual,review,read_json(args.expected_graph),sha_file(args.inventory));verify_stage_binding(args.stage.resolve(),actual,review,args.review_support.resolve());verify_pack(args.stage.resolve(),review['package_files'],args.zip)


# Collection is written separately below so tests can run without any native SDK.

def git_source_index(src,sources):
    """Inventory every selected GN source path, its actual byte hash and repository HEAD.
    Generated sources are recorded separately rather than pretending they are tracked.
    Additional legal files in source ancestor dirs are candidates for independent review.
    """
    cache={};rows=[];additional={};blockers=[];visited_dirs=set()
    for label in sorted(sources):
        name=label[2:]
        try:
            path=regular(src,name)
            if name.startswith('out-rh-nf/'):
                rows.append({'path':name,'sha256':sha_file(path),'generated':True});continue
            repo=None
            for parent in (path.parent,*path.parent.parents):
                if parent==src.parent:break
                if (parent/'.git').exists():repo=parent;break
            require(repo is not None,'source not in a checked out repository: '+name)
            rev=checkout_identity(repo,cache);root=repo.relative_to(src).as_posix()
            rows.append({'path':name,'repo_root':root,'revision':rev,'sha256':sha_file(path),'generated':False})
            for parent in (path.parent,*path.parent.parents):
                if not parent.is_relative_to(repo):break
                if parent in visited_dirs:break
                visited_dirs.add(parent)
                paths=list(parent.iterdir())
                for directory in [x for x in paths if x.is_dir() and not x.is_symlink() and x.name.lower() in ('license','licenses')]:paths.extend(x for x in directory.iterdir() if x.is_file())
                for child in paths:
                    if (LEGAL.match(child.name) or child.parent.name.lower() in ('license','licenses')) and child.is_file():
                        rel=child.relative_to(src).as_posix()
                        if rel not in additional:
                            real=regular(src,rel);raw=real.read_bytes()
                            require(command_bytes(['git','-C',repo,'show','HEAD:'+child.relative_to(repo).as_posix()])==raw,'untracked or altered source-adjacent legal text: '+rel)
                            additional[rel]={'path':rel,'repo_root':root,'revision':rev,'sha256':sha_bytes(raw),'size':len(raw)}
                if parent==repo:break
        except (OSError,ValueError,subprocess.SubprocessError) as exc:blockers.append(str(exc))
    return rows,additional,blockers


def independently_repeat_gn(root,src,gn):
    # `gn desc` re-evaluates toolchain/depot discovery. The r2 independent
    # invocation exited 1 in an ambient clean environment. Re-observe the
    # exact pinned builder context (same VS and depot checkout), then repeat
    # the exact command; equality to the sealed original JSON is STILL required.
    import build_noffmpeg_windows as builder
    depot=root/'depot';require(depot.is_dir() and depot.resolve()==depot and checkout_identity(depot,{})==builder.DEPOT_SHA,'independent GN depot source identity differs')
    vs=Path(regular(root/'evidence','vs_install.stdout').read_text(encoding='utf-8-sig').strip()).resolve()
    where=regular(Path(os.environ['ProgramFiles(x86)'])/'Microsoft Visual Studio/Installer','vswhere.exe')
    discovered=Path(command_bytes([where,'-latest','-products','*','-version','[17.0,18.0)','-requires','Microsoft.VisualStudio.Component.VC.Tools.x86.x64','-property','installationPath']).decode('utf-8-sig').strip()).resolve()
    require(vs.is_dir() and vs==discovered,'independent GN exact VS2022 context differs')
    builder.msvc_release_tools(vs)
    env=builder.gn_build_environment(builder.clean_env(os.environ),depot,vs)
    return subprocess.check_output([str(gn),'desc','--format=json',str(src/'out-rh-nf'),'*'],cwd=src,env=env,stderr=subprocess.PIPE,timeout=240)

def collect_native_graph(source,root,out,scratch,gn_json,reference,actual,evidence,*,emit=False,delta=None):
    """Same actual GN query, original notice and full source/adjacent closure on the held SDK.

    This is also the ordinary archive-only diagnostic entry. Output is private;
    stage markers carry only fixed phase names, exception classes and hashes.
    No review disposition or runtime/package approval is produced here.
    """
    evidence_dir=root/'evidence';sdk=root/'custom-sdk';wrapper=root/'sdk';src=wrapper/'webrtc-sys/libwebrtc/src';blockers=actual['hard_blockers']
    phase="checkout-clean"
    try:
        dirty=command_bytes(['git','-C',source,'status','--porcelain','--untracked-files=no']).decode().strip()
        require(not dirty,'tracked project source is dirty; exact checkout required')
        phase='source-pins'
        require(sha_file(regular(src,'DEPS'))=='dcf605b64a79a0ea7808b13bd9373a57d3bb441cb00436292ab865485a5ffdd3','WebRTC DEPS changed')
        phase='sdk-exact-copy'
        for sdk_name,source_name in [('lib/webrtc.lib','out-rh-nf/obj/webrtc.lib'),('args.gn','out-rh-nf/args.gn'),('webrtc.ninja','out-rh-nf/obj/webrtc.ninja'),('desktop_capture.ninja','out-rh-nf/obj/modules/desktop_capture/desktop_capture.ninja'),('LICENSE.md','out-rh-nf/LICENSE.md')]:
            require(file_record(regular(sdk,sdk_name))==file_record(regular(src,source_name)),'SDK copy differs from exact freshly built source output: '+sdk_name)
        phase='gn-tool-pin'
        gn_choices=['buildtools/win/gn/gn.exe','buildtools/win/gn.exe'];gn=next((regular(src,x) for x in gn_choices if (src/x).is_file()),None)
        require(gn is not None and sha_file(gn)=='154197d2da4217a7b1f607b5ec81981dc7e7a2b2257a7d6eba75fe1fb8075b07','unreviewed actual GN executable')
        phase='gn-input-path'
        gn_json=verified_gn_path(evidence_dir,gn_json)
        gn_sealed=file_record(gn_json)
        phase='gn-independent-query'
        gn_actual=independently_repeat_gn(root,src,gn)
        phase='gn-query-bound'
        require(0<len(gn_actual)<=64*1024*1024,'independent GN query exceeds review bound')
        phase='gn-json-equivalence'
        require(json.loads(gn_actual,object_pairs_hook=no_duplicates)==read_json(gn_json),'supplied GN JSON does not match independently repeated actual GN query')
        verified_gn_path(evidence_dir,gn_json,gn_sealed)
        phase='gn-closure-reference'
        actual['actual_graphs']={}
        for name,expected in reference['observed_graphs'].items():
            path=regular(evidence_dir,name);text=path.read_text(encoding='utf-8-sig');count=len(re.findall(r'^ *//',text,re.M));actual['actual_graphs'][name]={'sha256':sha_file(path),'targets':count}
            if actual['actual_graphs'][name]!=expected:blockers.append('production GN graph differs from observed exact reference: '+name)
        phase='native-original-notices'
        actual['native_notices'],hard,actual['generated_notice_headings']=scan_native(reference,src,wrapper,sdk,scratch);blockers.extend(hard)
        if emit:
            print('NATIVE_REVIEW_GRAPH_SUMMARY',json.dumps(actual['actual_graphs'],sort_keys=True),flush=True)
            print('NATIVE_REVIEW_HEADINGS',json.dumps(actual['generated_notice_headings']),flush=True)
            for row in actual['native_notices']:print('NATIVE_REVIEW_NOTICE',json.dumps({k:v for k,v in row.items() if k in {'component','path','source','source_path','revision','sha256','size'}},sort_keys=True),flush=True)
        phase='gn-active-json-source-closure'
        data=read_json(gn_json);labels,sources,components=gn_inventory(data)
        require(len(labels)==actual['actual_graphs']['gn_default_deps.stdout']['targets']+1,'GN JSON/text target count differs')
        raw_targets={line.strip().split()[0] for line in regular(evidence_dir,'gn_default_deps.stdout').read_text(encoding='utf-8-sig').splitlines() if line.strip().startswith('//')}
        require(raw_targets==labels-{'//:default'},'GN JSON and actual production target names differ')
        require(not any(UNREVIEWED_CODEC_LIB.search(label) for label in labels) and not UNREVIEWED_CODEC_LIB.search(regular(evidence_dir,'archive_members.stdout').read_text(encoding='utf-8-sig')),'unexpected unreviewed AAC/HEVC/H264 codec library references')
        if emit:
            require(len(labels)<5000 and len(sources)<20000,'unexpectedly excessive source evidence; keep private')
            for label in sorted(labels):print('NATIVE_REVIEW_GN_LABEL',json.dumps(label),flush=True)
        if delta:require('g722' not in components and not any(re.search(r'(?i)g722',x) for x in labels|sources),'actual native G.722 target/source still present')
        extra=components-headings(reference)
        if extra:blockers.append('unclassified active GN third_party targets (including generator-skipped/build-only candidates): '+', '.join(sorted(extra)))
        # Source files, additional ancestor notices and generated output all remain private diagnostic evidence.
        phase='gn-source-and-adjacent-inventory'
        source_rows,additional,issues=git_source_index(src,sources);blockers.extend(issues)
        actual['active_third_party_targets']=sorted(components);actual['gn_source_count']=len(source_rows)
        target_rows={label:{'type':data[label].get('type','unknown'),'deps':sorted(gn_label(dep) for dep in data[label].get('deps',[])),'sources':sorted(gn_source(path) for path in data[label].get('sources',[]))} for label in sorted(labels)}
        source_index={'labels':sorted(labels),'targets':target_rows,'sources':source_rows,'candidate_adjacent_notices':additional,'source_roots':sorted({x.get('repo_root','GENERATED') for x in source_rows})}
        phase='gn-source-index'
        write_json(out/'gn-target-source-inventory.json',source_index);actual['gn_target_source_inventory_sha256']=sha_file(out/'gn-target-source-inventory.json')
        exact_source_paths={x['checkout']+'/'+x['path'] if x['checkout'] else x['path'] for row in reference['components'].values() for x in row['files'] if x['root']=='webrtc'}
        additional_only=sorted(set(additional)-exact_source_paths)
        actual['additional_notice_review_required']=additional_only
        # All actual source-adjacent legal bytes must be preserved, not silently dropped.
        phase='source-adjacent-notices'
        for name in additional_only:
            row=additional[name];raw=regular(src,name).read_bytes();actual['native_notices'].append({'component':'source-adjacent','source_path':name,'revision':row['revision'],**copy_bytes(scratch,'third-party/native/source-adjacent/'+name,raw)})
        actual['review_decisions'].append('gn-target-source-and-adjacent-notices-completeness')
        verified_gn_path(evidence_dir,gn_json,gn_sealed)
        evidence['gn-json']=gn_sealed
        actual['native_graph_diagnostic']={'status':'complete','phase':'complete'}
        print('NATIVE_REVIEW_NATIVE_GRAPH_STAGE '+json.dumps(actual['native_graph_diagnostic'],sort_keys=True),flush=True)
    except (OSError,ValueError,subprocess.SubprocessError,KeyError) as exc:
        blockers.append(str(exc))
        actual['native_graph_diagnostic']={'status':'blocked','phase':phase,'error_class':type(exc).__name__,'private_reason_sha256':sha_bytes(str(exc).encode())}
        print('NATIVE_REVIEW_NATIVE_GRAPH_STAGE '+json.dumps(actual['native_graph_diagnostic'],sort_keys=True),flush=True)


def collect(project,root,out,gn_json,emit=False,features='voice-vp8-only',source_project=None,stage_provenance=None,native_reference_review=None,native_reference_review_sha256=None,native_reference_review_record_commit=None,prior_inventory=None):
    """Private isolated collector: no source modification or binary package creation."""
    require(not out.exists() and not out.is_relative_to(project) and not out.is_relative_to(root) and not out.is_relative_to(source_project.resolve() if source_project else project),'fresh external diagnostic directory required')
    if emit:require(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted','source-evidence log export only on hosted runner')
    out.mkdir(parents=True);scratch=out/'notice-material';scratch.mkdir()
    evidence_dir=root/'evidence';sdk=root/'custom-sdk';wrapper=root/'sdk';src=wrapper/'webrtc-sys/libwebrtc/src'
    reference=read_json(REFERENCE);actual={'status':'DIAGNOSTIC-NOT-APPROVED','target':TARGET,'features':features,'rustflags':'-C target-feature=+crt-static','hard_blockers':[],'review_decisions':sorted(KNOWN_DECISIONS)}
    require(features in ALLOWED_FEATURES,'unexpected actual requested feature scope')
    source=source_project.resolve() if source_project else project;require(bool(source_project)==bool(stage_provenance),'source-project and stage-provenance must be supplied together')
    proof=None
    if features==FINAL_FEATURES:
        require(source_project and stage_provenance,'final inventory requires the independently sealed member source; no stock registry fallback')
        proof=selected_sources.collector_proof(source,project,stage_provenance.absolute())
    elif stage_provenance:
        proof=staged_bridge.verify_stage(source,project,stage_provenance.resolve())
    blockers=actual['hard_blockers'];evidence={};actual['evidence']=evidence
    if features==FINAL_FEATURES:actual['review_decisions']+=['hexf-parse-cc0-declaration','renderer-binding-source-lineage-and-system-runtime','gpui-d3d11-same-pe-shaders-and-compiler-rights','gpui-original-apache-and-verified-modifications']
    if proof:
        actual['source_stage_provenance_sha256']=proof['stage_provenance_sha256'];actual['source_stage_manifests']=proof['staged_manifest_hashes'];actual['review_decisions'].append('participant-gain-bridge-original-source-and-modifications');evidence['stage-provenance']=file_record(stage_provenance.resolve())
    if features==FINAL_FEATURES:
        for label,relative_path,key in [('original-two-media-source-proof','gain-baseline/stage-prov.json','media_stage_proof_sha256'),
                ('modified-renderer-source-proof','gpui-clipboard-prov.json','renderer_stage_proof_sha256')]:
            row=file_record(regular(project.parent,relative_path))
            require(row['sha256']==proof[key],'intermediate source proof changed after selection')
            evidence[label]=row
    required_evidence={'gclient_revinfo.stdout','patched_diff.stdout','gn_args.stdout','gn_webrtc_deps.stdout','gn_default_deps.stdout','archive_members.stdout','archive_symbols.stdout','archive_demangled_symbols.stdout','archive_undefined_symbols.stdout','relayhush-desktop.map','pe_headers.stdout','pe_dependents.stdout','pe_imports.stdout','final_evidence_screen.stdout','desktop_self_check.stdout','native_media_tests.stdout','custom_codec_capability.stdout','rustc_version.stdout',
        # A distinct distribution-review build records server and machine compiler artifacts.
        'server.map','server_headers.stdout','server_dependents.stdout','server_imports.stdout','desktop_artifacts.jsonl','server_artifacts.jsonl','package_runtime_acceptance.json','native_toolchain_provenance.json'}
    if proof:required_evidence.add('desktop_cargo_metadata.json')
    if features==FINAL_FEATURES:required_evidence.update({'gpui-linked-shaders.json','gpui-shader-compiler-binding.json'})
    for name in sorted(required_evidence):
        try:evidence[name]=file_record(regular(evidence_dir,name))
        except (OSError,ValueError) as exc:blockers.append(str(exc))
    for name in ('args.gn','webrtc.ninja','desktop_capture.ninja','LICENSE.md','lib/webrtc.lib'):
        try:evidence['sdk/'+name]=file_record(regular(sdk,name))
        except (OSError,ValueError) as exc:blockers.append(str(exc))
    require(evidence.get('sdk/lib/webrtc.lib',{}).get('size',0)>1_000_000,'missing actual custom SDK archive; do not inventory a stock substitute')
    require(evidence['sdk/lib/webrtc.lib']['sha256']!='0'*64,'invalid SDK hash')
    actual['checkout']=checkout_identity(source,{})
    actual['hosted_run']={'run_id':os.environ.get('GITHUB_RUN_ID',''),'run_attempt':os.environ.get('GITHUB_RUN_ATTEMPT','')}
    delta=None
    review_inputs=(native_reference_review,native_reference_review_sha256,native_reference_review_record_commit,prior_inventory)
    require(not any(review_inputs) or all(review_inputs),'all four separate immutable reference-review and initial-inventory arguments required')
    if all(review_inputs):
        require(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted','post-run independent reference review restricted to same hosted runner')
        delta_raw=native_reference_review.read_bytes();require(sha_bytes(delta_raw)==native_reference_review_sha256,'external independently authenticated reference record bytes differ')
        delta=read_json(native_reference_review);prior=read_json(prior_inventory)
        reference=independent_native_reference(reference,delta,prior,delta_sha=native_reference_review_sha256,prior_sha=sha_file(prior_inventory),record_commit=native_reference_review_record_commit,source_commit=actual['checkout'],run_id=actual['hosted_run']['run_id'],run_attempt=actual['hosted_run']['run_attempt'],patch_sha=sha_file(regular(source,'tools/native-sdk/patches/no-g722-builtins.patch')))
        actual['native_reference_review']={'sha256':native_reference_review_sha256,'record_commit':native_reference_review_record_commit,'initial_inventory_sha256':sha_file(prior_inventory)};evidence['independent-native-reference-review']=file_record(native_reference_review);evidence['initial-candidate-inventory']=file_record(prior_inventory)
    collect_native_graph(source,root,out,scratch,gn_json,reference,actual,evidence,emit=emit,delta=delta)
    # True Windows host and actual rustc commit; query-only host models never approved.
    try:
        rust_version=command_bytes(['rustc','-Vv']).decode();actual['host']=re.search(r'^host: (.+)$',rust_version,re.M).group(1)
        require(sys.platform=='win32' and actual['host']==TARGET,'actual Windows x64 compiler required (not model)')
        require(os.environ.get('RUSTFLAGS')==actual['rustflags'] and not os.environ.get('CARGO_ENCODED_RUSTFLAGS') and not os.environ.get('RUSTC') and not os.environ.get('RUSTC_WRAPPER'),'unexpected native CRT/compiler flags or wrapper')
        require(Path(os.environ.get('LK_CUSTOM_WEBRTC','')).resolve()==sdk.resolve(),'native source SDK path not exact')
        if features==FINAL_FEATURES:
            selected_sources.collect_selected_inventory(source,project,stage_provenance.absolute(),out/'rust-inventory.json',out/'rust-diagnostic')
        else:
            inventory.inventory(project,out/'rust-inventory.json',features,out/'rust-diagnostic',source,proof)
        actual['rust_inventory']=read_json(out/'rust-inventory.json')
        try:
            expected_scope=expected_scope_graph(features,project);fields=('packages','workspace','patched_packages','cargo_lock_sha256','rust_commit','feature','target')
            require(all(actual['rust_inventory'].get(k)==expected_scope.get(k) for k in fields),'actual Windows cargo graph differs from separately pinned expected scope')
        except (ValueError,OSError,KeyError) as exc:blockers.append('independent exact graph reference: '+str(exc))
        for role in ('desktop','server'):
            trace=compiler_artifact_inventory(regular(evidence_dir,role+'_artifacts.jsonl'));write_json(out/(role+'-cargo-artifacts.json'),trace);actual[role+'_artifacts']=trace
        for role in ('desktop','server'):
            own=[r for r in actual[role+'_artifacts']['artifacts'] if r['id'].startswith('relayhush-'+role+'@') and 'bin' in r['kind']]
            require(len(own)==1,'missing unambiguous actual compiled '+role+' binary artifact')
            compiled_features(role,features,own[0]['features'])
        registry=set(actual['desktop_artifacts']['registry_ids'])|set(actual['server_artifacts']['registry_ids'])
        expected={f"{p['name']}@{p['version']}" for p in actual['rust_inventory']['packages']}
        require(registry==expected,'compiled registry IDs differ from actual normal/build Cargo resolver: '+str(sorted(registry^expected)))
        local_ids=set(actual['desktop_artifacts']['workspace_ids'])|set(actual['server_artifacts']['workspace_ids']);expected_local={p['name']+'@'+p['version'] for p in actual['rust_inventory']['workspace']+actual['rust_inventory'].get('patched_packages',[])}
        require(local_ids==expected_local,'compiled local/patched package IDs differ from actual resolver: '+str(sorted(local_ids^expected_local)))
        # Rust toolchain original notices (not generic MIT substitution).
        rust_home=Path(command_bytes(['rustc','--print','sysroot']).decode().strip())
        original=rust_home/'share/doc/rust/html'
        actual['rust_toolchain_notices']=[]
        for name in ('COPYRIGHT-library.html','COPYRIGHT.html'):
            raw=regular(original,name).read_bytes();actual['rust_toolchain_notices'].append(copy_bytes(scratch,'third-party/rust-toolchain/'+name,raw))
        actual['rust_toolchain_notices'].append(copy_bytes(scratch,'third-party/rust-toolchain/rustc-version.txt',rust_version.encode()))
    except (OSError,ValueError,subprocess.SubprocessError,KeyError,AttributeError) as exc:blockers.append(str(exc))
    # Never infer clean media from native archive alone; per-binary actual fresh
    # release, import review and acceptance evidence is required.
    actual['executables']={}
    for role,relative in [('desktop','cargo-target/'+TARGET+'/release/relayhush-desktop.exe'),('server','server-cargo-target/'+TARGET+'/release/relayhush-server.exe')]:
        try:actual['executables']['relayhush-'+role+'.exe']=file_record(regular(root,relative))
        except (OSError,ValueError) as exc:blockers.append(str(exc))
    if features==FINAL_FEATURES:
        try:
            from gpui_embedded_shaders import recheck
            pe=regular(root,'cargo-target/'+TARGET+'/release/relayhush-desktop.exe')
            doc=regular(evidence_dir,'gpui-linked-shaders.json')
            recheck(root/'cargo-target',pe,read_json(doc),actual['executables']['relayhush-desktop.exe'])
            require(file_record(doc)==evidence['gpui-linked-shaders.json'],'sealed renderer receipt changed during same-PE recheck')
            binding=regular(evidence_dir,'gpui-shader-compiler-binding.json');reproduced=read_json(binding)
            require(reproduced['status']=='exact-16-renderer-objects-reproduced-not-rights-approval' and reproduced['profile']=='release'
                    and reproduced['executable']==actual['executables']['relayhush-desktop.exe']
                    and reproduced['held_shader_receipt']==evidence['gpui-linked-shaders.json']
                    and reproduced['profile']==read_json(doc)['profile']=='release'
                    and reproduced['objects']==read_json(doc)['objects']
                    and reproduced['unique_objects']==read_json(doc)['unique_objects']
                    and reproduced['duplicate_groups']==read_json(doc)['duplicate_groups']
                    and file_record(binding)==evidence['gpui-shader-compiler-binding.json'],
                    'exact pinned Windows shader compiler reproduction missing or changed')
        except (OSError,ValueError,KeyError) as exc:blockers.append('exact GPUI renderer source objects/PE: '+str(exc))
    try:
        require('native voice compiled: true | OS: windows' in regular(evidence_dir,'desktop_self_check.stdout').read_text(encoding='utf-8-sig'),'actual native desktop self-check missing')
        require('NOFFMPEG_CANDIDATE_CAPABILITIES_VERIFIED' in regular(evidence_dir,'custom_codec_capability.stdout').read_text(encoding='utf-8-sig'),'actual no-H26x Opus/VP8 capabilities missing')
        require('SCREENING PASSED' in regular(evidence_dir,'final_evidence_screen.stdout').read_text(encoding='utf-8-sig'),'actual final child native archive/PE screen not passed')
        # Re-run the exact independently reviewed child screen on the same live
        # custom archive/map/imports, including its narrow six class signatures.
        verifier=regular(source,'scripts/verify_noffmpeg.py');combined=out/'desktop-imports-and-dependents.txt'
        combined.write_bytes(regular(evidence_dir,'pe_dependents.stdout').read_bytes()+b'\n'+regular(evidence_dir,'pe_imports.stdout').read_bytes())
        ar=verified_inspector('llvm-ar.exe');nm=verified_inspector('llvm-nm.exe');evidence['inspector-llvm-ar']=file_record(ar);evidence['inspector-llvm-nm']=file_record(nm)
        argv=[sys.executable,verifier,'--sdk',sdk,'--gn-deps',regular(evidence_dir,'gn_webrtc_deps.stdout'),'--gn-default-deps',regular(evidence_dir,'gn_default_deps.stdout'),*gn_repeat_args(evidence_dir,gn_json,evidence),'--llvm-ar',ar,'--llvm-nm',nm,'--source-root',src,'--gn-out',src/'out-rh-nf','--map',regular(evidence_dir,'relayhush-desktop.map'),'--imports',combined]
        if features==FINAL_FEATURES:argv+=['--cargo-artifacts',regular(evidence_dir,'desktop_artifacts.jsonl'),'--cargo-target',root/'cargo-target']
        if proof:argv+=['--cargo-metadata',regular(evidence_dir,'desktop_cargo_metadata.json'),'--staged-project',project]
        recheck=command_bytes(argv,cwd=source)
        verified_gn_path(evidence_dir,gn_json,evidence['gn-json'])
        require(b'SCREENING PASSED' in recheck,'independent repeated child archive/map/PE screen failed');(out/'repeated-noffmpeg-screen.txt').write_bytes(recheck)
        evidence['repeated-noffmpeg-screen']=file_record(out/'repeated-noffmpeg-screen.txt')
        actual['dlls']={}
        for role,dep,imp in [('desktop','pe_dependents.stdout','pe_imports.stdout'),('server','server_dependents.stdout','server_imports.stdout')]:
            text=regular(evidence_dir,dep).read_text(encoding='utf-8-sig')+'\n'+regular(evidence_dir,imp).read_text(encoding='utf-8-sig')
            names=sorted(set(x.lower() for x in re.findall(r'(?i)\b[a-z0-9_.-]+\.dll\b',text)));require(names,'missing actual DLL names: '+role);actual['dlls'][role]=names
        actual['runtime_map_object_aliases']={role:runtime_map_objects(regular(evidence_dir,name).read_text(encoding='utf-8-sig')) for role,name in [('desktop','relayhush-desktop.map'),('server','server.map')]}
        if (evidence_dir/'native_toolchain_observed.json').is_file():
            observed=regular(evidence_dir,'native_toolchain_observed.json');actual['native_toolchain_observed']=read_json(observed);evidence['native_toolchain_observed.json']=file_record(observed)
        server_scope=regular(evidence_dir,'server.map').read_text(encoding='utf-8-sig')+'\n'+regular(evidence_dir,'server_imports.stdout').read_text(encoding='utf-8-sig')
        require(not re.search(r'(?i)(webrtc\.lib|libwebrtc|livekit[-_]|ffmpeg|openh264|avcodec|avformat|avutil|libvpx|libaom|dav1d)',server_scope),'native media linked into independently built server')
        for name in ('pe_headers.stdout','server_headers.stdout'):
            require('8664 machine (x64)' in regular(evidence_dir,name).read_text(encoding='utf-8-sig'),'actual x64 PE evidence absent')
        runtime=read_json(regular(evidence_dir,'package_runtime_acceptance.json'))
        require(runtime.get('executables')==actual['executables'] and runtime.get('status')=='actual-exact-candidate-passed' and isinstance(runtime.get('checks'),dict) and {'private-server-auth-text','actual-opus-audio-duplex','actual-vp8-screen-evidence','privacy-revocation'}<=set(runtime['checks']) and all(v.get('status')=='passed' and v.get('evidence') for v in runtime['checks'].values()),'actual exact EXE runtime proof absent')
        actual['runtime_acceptance']=runtime
        toolchain=read_json(regular(evidence_dir,'native_toolchain_provenance.json'))
        require({'msvc','windows_sdk','clang','ninja','gn','rustc','static_runtime_objects','toolchain_notices'}<=set(toolchain) and all(toolchain[k] for k in ('msvc','windows_sdk','clang','ninja','gn','rustc','static_runtime_objects','toolchain_notices')),'incomplete exact actual MSVC/LLVM/static runtime identification')
        observed=actual['runtime_map_object_aliases'];declared=toolchain['static_runtime_objects'];require(isinstance(declared,dict) and set(declared)=={'desktop','server'},'runtime object provenance requires separate desktop/server records')
        for role,rows in declared.items():
            actual_aliases={(r['library_alias'].lower().removesuffix('.lib'),r['member']) for r in observed[role]};reviewed_aliases={(r['library_alias'].lower().removesuffix('.lib'),r['member']) for r in rows};require(actual_aliases==reviewed_aliases and all(HEX.fullmatch(r.get('library_sha256','')) and r.get('selected_library_identity') and r.get('official_terms_source') for r in rows),'actual runtime map aliases not reconciled to selected library bytes and terms: '+role)
        actual['native_toolchain_provenance']=toolchain;actual['native_toolchain_notices']=[]
        for row in toolchain['toolchain_notices']:
            require(isinstance(row.get('source'),str) and row['source'].startswith('https://') and isinstance(row.get('include'),bool) and HEX.fullmatch(row.get('sha256','')),'invalid actual runtime notice record')
            path=regular(evidence_dir,'toolchain-notices/'+row['path']);require(sha_file(path)==row['sha256'],'runtime notice actual source hash mismatch')
            if row['include']:
                actual['native_toolchain_notices'].append(copy_bytes(scratch,'third-party/native/toolchain/'+row['path'],checked_text(path.read_bytes())))
            else:require(row.get('reason'),'runtime notice exclusion unexplained; independent review required')
    except (OSError,ValueError,KeyError) as exc:blockers.append(str(exc))
    if delta:
        require(actual.get('gn_target_source_inventory_sha256')==delta['gn_target_source_inventory_sha256'] and canonical_json_sha(actual.get('native_notices',[]))==delta['native_notices_canonical_sha256'] and actual.get('executables')==delta['executables'] and evidence.get('sdk/lib/webrtc.lib')==delta['sdk_archive'],'actual same-runner reference/SDK/PE bytes changed after independent review')
    actual['review_decisions']=sorted(set(actual['review_decisions']))
    write_json(out/'candidate-inventory.json',actual)
    print('NATIVE_DISTRIBUTION_DIAGNOSTIC',len(blockers),'hard evidence blockers;',len(actual['review_decisions']),'independent decisions required; no ZIP or release')
    for item in blockers:print('BLOCKER',item[:260])
    if emit:
        require(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted','source-evidence log export only on hosted runner')
        # Only public upstream paths/revisions/hashes and phase IDs. Never raw
        # source bodies, compiler messages, absolute paths or binary bytes.
        source_index=out/'gn-target-source-inventory.json'
        if source_index.is_file():
            index=read_json(source_index);require(len(index['labels'])<5000 and len(index['sources'])<20000,'unexpectedly excessive source evidence; keep private')
            for label,row in index['targets'].items():print('NATIVE_REVIEW_GN_TARGET',json.dumps({'label':label,**row},sort_keys=True))
            for row in index['sources']:print('NATIVE_REVIEW_GN_SOURCE',json.dumps(row,sort_keys=True))
            for row in index['candidate_adjacent_notices'].values():print('NATIVE_REVIEW_ADJACENT_NOTICE',json.dumps(row,sort_keys=True))
        print('NATIVE_REVIEW_EVIDENCE_HASHES',json.dumps(evidence,sort_keys=True))
        print('NATIVE_REVIEW_REFERENCE_RECEIPT',json.dumps({'source_commit':actual['checkout'],'hosted_run':actual['hosted_run'],'initial_inventory_sha256':sha_file(out/'candidate-inventory.json'),'base_reference_sha256':sha_file(REFERENCE),'graphs':actual.get('actual_graphs',{}),'generated_notice_headings':actual.get('generated_notice_headings',[]),'generated_license_sha256':evidence.get('sdk/LICENSE.md',{}).get('sha256'),'gn_target_source_inventory_sha256':actual.get('gn_target_source_inventory_sha256'),'native_notices_canonical_sha256':canonical_json_sha(actual.get('native_notices',[])),'sdk_archive':evidence.get('sdk/lib/webrtc.lib'),'executables':actual.get('executables',{})},sort_keys=True),flush=True)
    return 1 if blockers else 0


if __name__=='__main__':
    try:raise SystemExit(main())
    except (ValueError,OSError,KeyError,TypeError,subprocess.SubprocessError,UnicodeError) as exc:
        print('NATIVE_PACKAGE_BLOCKED:',str(exc),file=sys.stderr);raise SystemExit(1)
