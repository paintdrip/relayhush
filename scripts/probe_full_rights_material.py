#!/usr/bin/env python3
"""Private ordinary stock material rehearsal; cannot approve or export a candidate.
Actual held linker maps/RSP/search/runtime archives, original Cargo/legal/shader
texts use production projection. GN/archive scale rows are explicitly inert,
not a claim to re-observe the custom SDK's source closure.
"""
from concurrent.futures import ThreadPoolExecutor
import hashlib,json,os,shutil,subprocess,sys,time
from pathlib import Path
import build_noffmpeg_windows as builder
import final_evidence_preflight as prereq
import final_native_candidate as final
import final_native_review_rendezvous as public
import native_archive_projection as archive_projection
import rights_review_material as rights
import msvc_license_identity as legal


def pin(raw):return rights.file_record_bytes(raw)
def write(path,raw):
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('xb') as f:f.write(raw)
    return pin(raw)


def scale_gn(folder):
    folder.mkdir();labels=['//:default']+['//fixture/target'+str(i)+':t' for i in range(1237)]
    data={name:{'type':'source_set','deps':[],'sources':[]} for name in labels};data[labels[0]]['deps']=labels[1:];rows=[]
    for i in range(6349):
        path='fixture/source'+str(i)+'.cc';data[labels[1+i%1237]]['sources'].append('//'+path)
        rows.append({'path':path,'repo_root':'.','generated':False,'revision':'a'*40,'sha256':'b'*64})
    index={'labels':labels,'sources':rows,'candidate_adjacent_notices':{},'targets':data,'source_roots':['.']}
    index_pin=write(folder/'gn-target-source-inventory.json', public.json_bytes(index))
    data[labels[0]]['inert_scale_padding']='';base=public.json_bytes(data);data[labels[0]]['inert_scale_padding']='x'*(17963072-len(base));raw=public.json_bytes(data)
    prereq.require(len(raw)==17963072,'ORDINARY_GN_ACTUAL_SIZE_FIXTURE');source_pin=write(folder/'gn-default.json',raw)
    g=public.verified_gn_rows(folder,folder,{'gn-json':source_pin},{'gn_target_source_inventory_sha256':index_pin['sha256']})
    prereq.require(len(g['targets'])==1238 and len(g['sources'])==6349,'ORDINARY_GN_SCALE_ROW_COUNT')
    return g


def scale_archive():
    rows=[]
    for i in range(2966):
        name='obj/fixture/'+str(i)+'/unit.obj';source='fixture/source'+str(i)+'.cc';h=hashlib.sha256(name.encode()).hexdigest()
        rows.append({'ordinal':i,'member':'unit.obj','raw_name':name,'normalized_name':name,'raw_name_sha256':h,
                     'object':{'size':128,'sha256':h},'archive_header_offset':100+i*200,'rule':'cxx','rule_sha256':h,
                     'origins':[source],'inputs':[{'path':source,'kind':'source-checkout','file':{'size':5,'sha256':'b'*64}}],'redacted':False})
    return archive_projection.validate({'schema':2,'rows':rows,'redacted_count':0,'complete':True,'raw':{'size':176231,'sha256':'a'*64},'archive':{'size':80506808,'sha256':'c'*64},'coff_second_linker_member_sha256':'d'*64})


def add_inert_observations(bundle,folder,roots):
    # Separate paths and pins, never substitute for the actual stock link or a
    # candidate inventory. These are r3 text lengths, with no executable bytes.
    sdk=folder/'fixture-sdk'
    sizes={'archive_members.stdout':176231,'archive_symbols.stdout':11771005,
           'archive_demangled_symbols.stdout':15226971,'archive_undefined_symbols.stdout':2537851,
           'gn_webrtc_deps.stdout':53357,'gn_default_deps.stdout':53367,
           'pe_dependents.stdout':1234,'pe_imports.stdout':30071,'server_dependents.stdout':979,
           'server_imports.stdout':14451,'sdk/args.gn':507,'sdk/webrtc.ninja':220237,
           'sdk/desktop_capture.ninja':38049}
    records={}
    line=b'inert rehearsal row\n'
    for name,size in sizes.items():
        path=sdk/name[4:] if name.startswith('sdk/') else folder/name
        records[name]=write(path,(line*(size//len(line)+1))[:size])
    receipt=final.regular(Path(os.environ['RUNNER_TEMP']).resolve()/'gpui-held-pe-shaders.json')
    records['gpui-linked-shaders.json']=write(folder/'gpui-linked-shaders.json',receipt.read_bytes())
    inventory={'evidence':records, 'gn_target_source_inventory_sha256':public.sha(folder/'gn-target-source-inventory.json')}
    rights.add_native_source_text(bundle,folder,sdk,inventory,roots)
    rights.add_gn_source_index(bundle,folder,inventory,roots)


def reconstructed_notices(collector,reproduction,originals,legal_bytes,notices):
    primary={};native=[]
    for (component,row),raw in zip(originals,legal_bytes,strict=True):
        prereq.require(hashlib.sha256(raw).hexdigest()==row['sha256'],'ORDINARY_ORIGINAL_NOTICE_HASH')
        name='third-party/native/'+component+'/'+row['root']+'/'+(row['checkout']+'/' if row['checkout'] else '')+row['path']
        native.append({'component':component,**row,'path':name,**write(notices/name,raw)})
        if row['generator_primary']:primary.setdefault(component,[]).append(raw)
    text=collector.render_generated(primary)
    headings=collector.notice_headings(text)
    raw=text.replace('\n','\r\n').encode('utf-8')
    prereq.require(len(native)==46 and len(headings)==23 and 'libc++' in headings and
                   set(headings)==collector.headings(collector.read_json(collector.REFERENCE))-{'g722'} and
                   pin(raw)==reproduction.CURRENT, 'ORDINARY_NATIVE_NOTICE_RECONSTRUCTION')
    name='third-party/native/webrtc/generated/LICENSE.md'
    native.append({'component':'webrtc','path':name,**write(notices/name,raw)})
    print('RH_ORDINARY_NATIVE_LICENSE_RECONSTRUCTION headings=23 originals=46 sha256='+pin(raw)['sha256'],flush=True)
    return native,headings


def project_actual_material(source,target,audit,sdk,roots,vswhere,msvc,env,evidence,records,links,folder):
    prereq.require(prereq.ordinary_checkout()==source,'ORDINARY_MATERIAL_CHECKOUT')
    review=folder/'review';review.mkdir();notices=review/'notice-material';notices.mkdir()
    bundle=rights.PrivateTextBundle(folder/'source-text');raw_selected=final.regular(audit/'selected.json').read_bytes();selected=json.loads(raw_selected)
    shutil.copytree(audit/'notices',review/'rust-diagnostic')
    sys.path.insert(0,str(source/'tools/native-notices'));import native_package_evidence as collector
    import reproduce_native_notice_baseline as reproduction
    reference=collector.read_json(collector.REFERENCE);originals=[]
    for component,c in sorted(reference['components'].items()):
        if component=='g722':continue
        for row in c['files']:originals.append((component,row))
    with ThreadPoolExecutor(max_workers=4) as pool:
        legal_bytes=list(pool.map(reproduction.fetch_original,[row for _,row in originals]))
    native,headings=reconstructed_notices(collector,reproduction,originals,legal_bytes,notices)
    version_before,_=prereq.rust_version_and_root(env);prereq.install_rust_notices(source,env,time.monotonic()+300)
    version,root=prereq.rust_version_and_root(env);prereq.require(version==version_before,'ORDINARY_MATERIAL_COMPILER_CHANGED')
    records['rustc_version.stdout']=write(evidence/'rustc_version.stdout',version.encode())
    rust=[]
    for name,raw in prereq.rust_notices.read_originals(root):
        path='third-party/rust-toolchain/'+name;rust.append({'path':path,**write(notices/path,raw)})
    path='third-party/rust-toolchain/rustc-version.txt';rust.append({'path':path,**write(notices/path,version.encode())})
    inv={'evidence':records,'native_toolchain_observed':{'link_inputs':links},'native_notices':native,'rust_toolchain_notices':rust,'rust_inventory':selected}
    print('RH_ORDINARY_MATERIAL_STAGE actual-held-maps-rsp-search-runtime',flush=True)
    rights.add_link_text(bundle,evidence,inv,roots)
    print('RH_ORDINARY_MATERIAL_STAGE exact-public-native-and-actual-Cargo-original-notices',flush=True)
    rights.add_original_notice_text(bundle,review,inv)
    installation=legal.observe(vswhere,msvc.parents[3],msvc,env);raw=rights.canonical(installation);bundle.add('toolchain/msvc-installation.json',raw,pin(raw),'installed-vs-identity-and-redist-observation')
    desktop=final.regular(target/builder.TARGET/'release/relayhush-desktop.exe');server=final.regular(target/builder.TARGET/'release/relayhush-server.exe')
    pins=final.executable_records(desktop,server);candidate={'commit':subprocess.check_output(['git','-C',str(source),'rev-parse','HEAD'],text=True).strip(),'tree':subprocess.check_output(['git','-C',str(source),'rev-parse','HEAD^{tree}'],text=True).strip(),'run_id':os.environ['GITHUB_RUN_ID'],'attempt':'1','executables':pins,'sdk_archive':final.file_record(sdk/'lib/webrtc.lib')}
    shader=final.regular(Path(os.environ['RUNNER_TEMP']).resolve()/'gpui-shader-compiler-binding.json');records['gpui-shader-compiler-binding.json']=write(evidence/'gpui-shader-compiler-binding.json',shader.read_bytes())
    print('RH_ORDINARY_MATERIAL_STAGE actual-held-shader-compiler-and-original-source',flush=True)
    rights.add_renderer_source_text(bundle,evidence,inv,roots,candidate)
    # GN source and native archive *scale* fixture, not a reconstruction of actual custom GN.
    print('RH_ORDINARY_MATERIAL_STAGE inert-gn-archive-scale-plus-actual-held-metadata',flush=True)
    gn=scale_gn(folder/'inert-gn');archive=scale_archive();rust_rows=public.package_rows(selected)
    add_inert_observations(bundle,folder/'inert-gn',roots)
    toolchain={'link_inputs':public.observed_link_inputs(links),'msvc_installation':legal.checked(installation)}
    cargo={role:public.cargo_artifacts(collector.compiler_artifact_inventory(audit/(role+'-artifacts.jsonl'))) for role in ('desktop','server')}
    map_runtime={role:public.actual_map_runtime(evidence/map_name) for role,map_name in [('desktop','relayhush-desktop.map'),('server','server.map')]}
    value={'schema':1,'status':'public-factual-evidence-not-approval','candidate':candidate,'inventory_sha256':'0'*64,'candidate_executables':pins,'raw_evidence_records':records,'hard_blocker_count':1,'hard_blocker_rows':[{'categories':['missing-proof'],'private_reason_sha256':'f'*64}],'review_decisions':[],'graphs':{},'native_reference':{},'gn':gn,'native_notice_headings':headings,'native_notices':public.native_notices(native),'staged_source_proof':{},'source_pins':{},'rust':rust_rows,'cargo_artifacts':cargo,'archive':archive,'scoped_symbols':{},'codec_list_source_sha256':{},'codec_bundle_proof':{},'g722_protocol_metadata':{},'toolchain':toolchain,'map_runtime':map_runtime,'dlls':{},'runtime':{'status':'ordinary-stock-diagnostic-not-final'},'private_stage_manifest':{}}
    proj=folder/'inert-public-scale.json';digest=public.write_json(proj,value);prereq.require(public.validate_public_json(proj)==value,'ORDINARY_FULL_PUBLIC_SCALE_VALIDATION');print('RH_ORDINARY_PUBLIC_SCALE_PASS bytes='+str(proj.stat().st_size)+' sha256='+digest+' source_rows=6349 archive_rows=2966 inert_gn_archive_actual_stock_rust_link_runtime_facts no_export',flush=True)
    label=rights.canonical({'scope':'ordinary-stock-held-link-and-original-public-legal-text; inert GN, archive, PE listing and symbol scale tests; reconstructed native LICENSE; no package or approval','public_scale':final.file_record(proj)})
    bundle.add('diagnostic-scope.json',label,pin(label),'ordinary-source-rehearsal')
    initial=pin(rights.canonical(inv));bundle.finish(candidate,initial);result=rights.verify_bundle(bundle.path,candidate,initial)
    print('RH_ORDINARY_FULL_MATERIAL_MANIFEST_PASS '+json.dumps({'manifest':result,'files':len(bundle.files),'bytes':bundle.total,'status':'stock-and-source-only-no-export-not-rights-approval'},sort_keys=True),flush=True)
