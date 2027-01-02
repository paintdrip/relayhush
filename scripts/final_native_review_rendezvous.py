#!/usr/bin/env python3
"""Allowlisted public review metadata and read-only same-host signed-record rendezvous.

No native binary, raw log, private path, code execution from review ref, package
publication, or automatic legal decision. The independent record is data only.
"""
import argparse
import base64
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.parse import quote, urlsplit
from urllib.request import build_opener, ProxyHandler, HTTPRedirectHandler, Request

import verify_noffmpeg as screen
import build_noffmpeg_windows as builder
import native_archive_projection as archive_projection

REPO='paintdrip/relayhush';REPO_ID='1511597455';OWNER_ID='108071652';OWNER='paintdrip'
REVIEW_REF='refs/heads/media-native-rights-review-20261231-r4'
REVIEW_BRANCH=REVIEW_REF.rsplit('/',1)[1]
REVIEW_DIR='tools/native-notices/review-rendezvous'
REVIEW_WORKFLOW='.github/workflows/native-media-review.yml'
REVIEW_SCRIPT='scripts/check_native_review_record.py'
REFERENCE_REF='refs/heads/media-native-rights-reference-20261231-r4'
REFERENCE_WORKFLOW='.github/workflows/native-media-reference-review.yml'
REFERENCE_DIR='tools/native-notices/native-reference-rendezvous'
REFERENCE_RECORD='reference-review-record.json'
RECORD='review-record.json'
MAX_JSON=16*1024*1024;MAX_GN_INPUT=64*1024*1024;MAX_RECORD=2*1024*1024;MAX_PROOF=1024*1024;MAX_PROOFS=120
HEX64=re.compile(r'[a-f0-9]{64}');HEX40=re.compile(r'[a-f0-9]{40}')
ID=re.compile(r'[A-Za-z0-9_.+@-]{1,180}')
REL=re.compile(r'[A-Za-z0-9_.+@/-]{1,320}')
GN=re.compile(r'//[A-Za-z0-9_.+@/:()=-]{1,350}')
SYMBOL=re.compile(r'[A-Za-z0-9_?$@.<>:+~,-]{1,400}')
CORE_REVIEW_FILES={'review.json','expected-graph.json','component-dispositions.json','proofs/installer-toolchain-review.json','proofs/approved-native-installer.json'}
STAGE_ARTIFACT_NAME='native-final-review-evidence-json'

class RendezvousError(Exception):pass

def require(c,msg):
    if not c:raise RendezvousError(msg)

def duplicate_free(pairs):
    out={}
    for k,v in pairs:
        require(k not in out,'DUPLICATE_JSON_FIELD');out[k]=v
    return out

def sha_bytes(raw):return hashlib.sha256(raw).hexdigest()
def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def regular(path):
    require(path.is_file() and path.resolve()==path,'UNSAFE_OR_MISSING_FILE');return path
def file_record(path):
    regular(path);return {'size':path.stat().st_size,'sha256':sha(path)}
def read_json(path,maximum=MAX_JSON):
    raw=regular(path).read_bytes();require(len(raw)<=maximum,'JSON_SIZE_LIMIT')
    return json.loads(raw.decode('utf-8-sig'),object_pairs_hook=duplicate_free)
def read_verified_gn_input(evidence,records):
    """Only the independently repeated and sealed actual GN input may use the
    same 64 MiB input bound as its private collector; public JSON stays 16 MiB.
    """
    require('gn-json' in records,'PUBLIC_GN_INPUT_INDEPENDENT_PIN_MISSING')
    expected=record(records['gn-json']);path=regular(evidence/'gn-default.json')
    require(0<expected['size']<=MAX_GN_INPUT and path.stat().st_size==expected['size'],'PUBLIC_GN_INPUT_PIN_OR_SIZE')
    with path.open('rb') as stream:raw=stream.read(expected['size']+1)
    require(len(raw)==expected['size'] and sha_bytes(raw)==expected['sha256'],'PUBLIC_GN_INPUT_PIN_OR_SIZE')
    value=json.loads(raw.decode('utf-8-sig'),object_pairs_hook=duplicate_free)
    require(file_record(path)==expected,'PUBLIC_GN_INPUT_CHANGED')
    return value

def verified_gn_rows(evidence,review_root,records,inventory):
    graph=read_verified_gn_input(evidence,records)
    path=regular(review_root/'gn-target-source-inventory.json')
    digest=hex64(inventory.get('gn_target_source_inventory_sha256'))
    with path.open('rb') as stream:raw=stream.read(MAX_JSON+1)
    require(0<len(raw)<=MAX_JSON and sha_bytes(raw)==digest,'PUBLIC_GN_INDEX_PIN_OR_SIZE')
    index=json.loads(raw.decode('utf-8-sig'),object_pairs_hook=duplicate_free)
    rows=gn_rows(graph,index)
    require(rows['targets'] and rows['sources'],'PUBLIC_GN_EMPTY_GRAPH')
    return rows


def json_bytes(value):
    return (json.dumps(value,ensure_ascii=True,sort_keys=True,separators=(',',':'))+'\n').encode('ascii')
def write_json(path,value,maximum=MAX_JSON):
    raw=json_bytes(value);require(len(raw)<=maximum,'JSON_SIZE_LIMIT')
    with path.open('xb') as f:f.write(raw)
    return sha_bytes(raw)

def token(value,pattern=ID):
    require(isinstance(value,str) and pattern.fullmatch(value) is not None,'UNSAFE_PUBLIC_IDENTIFIER');return value

def relative(value):
    token(value,REL);p=PurePosixPath(value)
    require(not p.is_absolute() and p.as_posix()==value and not any(part in ('..','.') for part in p.parts),'UNSAFE_PUBLIC_RELATIVE_PATH');return value

def hex64(value):return token(value,HEX64)
def hex40(value):return token(value,HEX40)
def count(value):
    require(type(value) is int and 0<=value<=1000000000000,'UNSAFE_COUNT');return value
def bool_value(value):
    require(type(value) is bool,'UNSAFE_BOOLEAN');return value
def record(value):
    require(isinstance(value,dict) and set(value)=={'size','sha256'},'INVALID_FILE_RECORD')
    return {'size':count(value['size']),'sha256':hex64(value['sha256'])}
def brief(value):
    require(isinstance(value,str) and len(value)<=400 and all(32<=ord(c)<127 for c in value) and not re.search(r'(?i)https?://|[a-z]:[\\/]|password|credential|bearer|private[._ -]?key|token[=:]|secret[=:]',value),'UNSAFE_PUBLIC_STATUS_TEXT')
    return value
def feature(value):return token(value,re.compile(r'[A-Za-z0-9_.+@,/-]{0,500}'))
def public_url(value):
    if value is None:return None
    require(isinstance(value,str) and len(value)<=400,'UNSAFE_PUBLIC_URL')
    if value=='registry+https://github.com/rust-lang/crates.io-index':return value
    p=urlsplit(value);require(p.scheme=='https' and p.hostname is not None and not p.username and not p.password and not p.query and not p.fragment and p.port is None and re.fullmatch(r'[A-Za-z0-9.-]{1,120}',p.hostname) and re.fullmatch(r'[A-Za-z0-9_./+@~=-]{0,280}',p.path),'UNSAFE_PUBLIC_URL')
    return value
def bounded(values,limit):
    require(isinstance(values,list) and len(values)<=limit,'ROW_COUNT_LIMIT');return values

def native_notices(rows):
    out=[]
    for row in bounded(rows,10000):
        require(isinstance(row,dict),'INVALID_NOTICE_ROW')
        item={'component':token(row['component']),'path':relative(row['path']),'sha256':hex64(row['sha256']),'size':count(row['size'])}
        if 'revision' in row:item['revision']=hex40(row['revision'])
        if 'source_path' in row:item['source_path']=relative(row['source_path'])
        if 'checkout' in row:item['checkout']=relative(row['checkout']) if row['checkout'] else ''
        if 'root' in row:item['root']=token(row['root'])
        if 'generator_primary' in row:item['generator_primary']=bool_value(row['generator_primary'])
        if 'source' in row:item['source']=row['source'] if row['source']=='generated-by-pinned-upstream-build' else public_url(row['source'])
        out.append(item)
    return out

def gn_rows(data,source_index):
    labels=[];sources=[];adjacent=[]
    for label in bounded(source_index.get('labels',[]),5000):
        label=token(label,GN);row=data[label];kind=token(row['type'])
        labels.append({'label':label,'type':kind,'deps':[token(dep,GN) for dep in bounded(row.get('deps',[]),5000)],'sources':[token(src,GN) for src in bounded(row.get('sources',[]),20000)]})
    for row in bounded(source_index.get('sources',[]),20000):
        item={'path':relative(row['path']),'sha256':hex64(row['sha256']),'generated':bool_value(row['generated'])}
        if not item['generated']:
            item['repo_root']=row['repo_root'] if row['repo_root']=='.' else relative(row['repo_root']);item['revision']=hex40(row['revision'])
        sources.append(item)
    entries=source_index.get('candidate_adjacent_notices',{});require(isinstance(entries,dict) and len(entries)<=10000,'ADJACENT_NOTICE_LIMIT')
    for key,row in sorted(entries.items()):
        adjacent.append({'path':relative(key),'repo_root':row['repo_root'] if row['repo_root']=='.' else relative(row['repo_root']),'revision':hex40(row['revision']),'sha256':hex64(row['sha256']),'size':count(row['size'])})
    return {'targets':labels,'sources':sources,'adjacent':adjacent}

def blocker_rows(values):
    rows=[]
    for value in bounded(values,10000):
        if isinstance(value,dict):
            reason=value.get('reason','');package=value.get('package')
        else:reason=value;package=None
        require(isinstance(reason,str) and len(reason)<=1024*1024,'INVALID_BLOCKER')
        categories={'license/notice':r'(?i)license|notice|copyright|patent','actual-runtime':r'(?i)runtime|opus|screen|revocation|acceptance','toolchain/CRT':r'(?i)runtime objects|toolchain|msvc|clang|ucrt|library','cargo/graph':r'(?i)cargo|graph|feature|target|registry','windows/PE':r'(?i)windows|PE |map|import|dll|archive','missing-proof':r'(?i)missing|absent|required|not observed'}
        tags=[name for name,pattern in categories.items() if re.search(pattern,reason)]
        row={'categories':tags or ['other-review'], 'private_reason_sha256':sha_bytes(reason.encode())}
        if package:row['package']=token(package)
        rows.append(row)
    return rows

# Only these three previously public frozen model strings exceed the general
# 500-character identifier bound. Keep that general bound unchanged everywhere.
WINDOWS_FEATURE_SELECTIONS={
    ('windows','0.62.2'):(1779,'6f795966d55a3a6045007308a5ec2f4d6861ffda1839fb196d490af4807259a8'),
    ('windows-sys','0.52.0'):(665,'63118351b353365eb8ebe6282ed73a2364b92d80cabbb2f6fb56be11912ff916'),
    ('windows-sys','0.61.2'):(681,'d02c20698bb52033ddd6bbfe50ae85aa23df246923b04d1374197ce71cda34a4'),
}
def public_source_features(package,value,*,ordinary_january=False):
    if not isinstance(value,str) or len(value)<=500:return feature(value)
    identity=(package['name'],package['version'])
    if ordinary_january and identity==('windows','0.62.2'):
        # Independently reconstructed Hs feature set for the ordinary source audit.
        require(len(value)==1839 and value.isascii() and
                sha_bytes(value.encode('ascii'))=='ab4e033e946673eab349ae0f068c5e5c6032be1cf81e94fe78d9759f77066a05',
                'UNREVIEWED_LONG_WINDOWS_FEATURE_SELECTION')
        return value
    require(identity in WINDOWS_FEATURE_SELECTIONS and value.isascii() and len(value)<=1779 and
            bool(re.fullmatch(r'[A-Za-z0-9_,]+',value)) and (len(value),sha_bytes(value.encode('ascii')))==WINDOWS_FEATURE_SELECTIONS[identity],
            'UNREVIEWED_LONG_WINDOWS_FEATURE_SELECTION')
    return value


def package_rows(inventory,*,ordinary_january=False):
    def one(row,patched=False):
        item={'name':token(row['name']),'version':token(row['version']),'source':'patched-registry-source' if patched else public_url(row['source']),'checksum':hex64(row['checksum']),'features':[public_source_features(row,v,ordinary_january=ordinary_january) for v in bounded(row['features'],1000)],'license':brief(row['license']) if row.get('license') else None}
        if patched:
            require(row['source']=='patched-registry-source','PATCHED_REGISTRY_SOURCE_MARKER')
            item.update(original_source=public_url(row['original_source']),path=relative(row['path']),original_files_sha256=hex64(row['original_files_sha256']),patched_files_sha256=hex64(row['patched_files_sha256']),patch_manifest_sha256=hex64(row['patch_manifest_sha256']),changed_files=[{'path':relative(x['path']),'before_sha256':hex64(x['before_sha256']),'after_sha256':hex64(x['after_sha256'])} for x in bounded(row['changed_files'],1000)])
        if row.get('repository'):
            try:item['repository']=public_url(row['repository'])
            except RendezvousError:item['repository']=None
        vcs=row.get('vcs',{})
        if vcs.get('git',{}).get('sha1'):
            item['vcs_commit']=hex40(vcs['git']['sha1'])
        for field in ('archive_notices','embedded_notices'):
            d=row.get(field,{});require(isinstance(d,dict) and len(d)<=1000,'PACKAGE_NOTICE_LIMIT')
            item[field]={relative(k):hex64(v) for k,v in sorted(d.items())}
        inherited=[]
        for notice in bounded(row.get('inherited_notices',[]),1000):
            inherited.append({'url':public_url(notice['url']),'revision':hex40(notice['revision']),'sha256':hex64(notice['sha256']),'repository':public_url(notice['repository']),'upstream_path':relative(notice['upstream_path'])})
        item['inherited_notices']=inherited;return item
    rows=[one(row) for row in bounded(inventory.get('packages',[]),2000)]
    modified=bounded(inventory.get('patched_packages',[]),3);names={(p['name'],p['version']) for p in modified}
    known={('libwebrtc','0.5.2'),('webrtc-sys','0.4.2')}
    require(len(names)==len(modified) and (names<=known or names==known|{('gpui','0.3.0')}),'UNREVIEWED_PATCHED_SOURCE_SET')
    if ('gpui','0.3.0') in names:
        import sys
        sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools/native-notices'))
        import gpui_candidate_sources as selected
        renderer=next(p for p in modified if p['name']=='gpui')
        expected=next(p for p in selected.expected_graph()['patched_packages'] if p['name']=='gpui')
        require(renderer==expected,'UNREVIEWED_RENDERER_NOTICE_OR_MODIFICATIONS')
    patched=[one(row,True) for row in modified]
    workspace=[]
    for row in bounded(inventory.get('workspace',[]),100):
        item={'name':token(row['name']),'version':token(row['version']),'features':[feature(v) for v in bounded(row['features'],1000)]}
        if 'first_party_source' in row:
            src=row['first_party_source'];item['first_party_source']={'manifest_path':relative(src['manifest_path']),'license':brief(src['license']),'manifest_sha256':hex64(src['manifest_sha256']),'source_files':{relative(k):hex64(v) for k,v in src['source_files'].items()}}
        workspace.append(item)
    return {'packages':rows,'patched_packages':patched,'workspace':workspace,'blocker_count':len(inventory.get('blockers',[])),'blocker_rows':blocker_rows(inventory.get('blockers',[]))}

def cargo_artifacts(inventory):
    out=[]
    for row in bounded(inventory.get('artifacts',[]),5000):
        out.append({'id':token(row['id']),'kind':[token(k) for k in bounded(row['kind'],20)],'features':[feature(v) for v in bounded(row['features'],1000)],'generated_or_host':bool_value(row['generated_or_host'])})
    return out

def scoped_symbols(path,scope):
    if not path.is_file():return None
    text=regular(path).read_text(encoding='utf-8-sig')
    if scope=='map':total,rows=screen.forbidden_map_findings(text)
    else:total,rows=screen.forbidden_symbol_findings(text)
    clean=[]
    for row in rows:
        item={'identifier':row['identifier'] if row['identifier']=='<redacted>' else token(row['identifier'],SYMBOL),'tokens':[token(x) for x in row['tokens']]}
        if scope=='map':
            item['object']=row['object'] if row['object']=='<unknown>' else token(row['object'],re.compile(r'[A-Za-z0-9_.-]+:[A-Za-z0-9_.-]+\.obj'));item['line_sha256']=hex64(row['line_sha256'])
        else:
            item['member']=row['member'] if row['member'] in ('<redacted>','<unknown>') else token(row['member']);item['identifier_sha256']=hex64(row['identifier_sha256'])
        clean.append(item)
    return {'raw':file_record(path),'lines':len(text.splitlines()),'forbidden_match_count':total,'scoped_rows':clean}

def observed_link_library(row):
    require(set(row)=={'root','relative_path','name','sha256','size'} and row['root'] in {'msvc','windows-sdk','clang','rust-toolchain'},'PUBLIC_LINK_LIBRARY_RECORD_SCHEMA')
    relative_path=relative(row['relative_path']);name=token(row['name'],re.compile(r'[A-Za-z0-9_.+-]{1,180}\.lib'))
    require(PurePosixPath(relative_path).name.lower()==name,'PUBLIC_LINK_LIBRARY_NAME_MISMATCH')
    return {'root':row['root'],'relative_path':relative_path,'name':name,'sha256':hex64(row['sha256']),'size':count(row['size'])}

def observed_duplicate_group(group,members,archive_count):
    fields={'map_member','resolution','candidates','second_linker_member_sha256','mapped_symbol_count',
            'unparsed_map_rows','unresolved_map_symbol_count','symbol_directory_matches','selected_archive_indices'}
    require(isinstance(group,dict) and set(group)==fields,'PUBLIC_DUPLICATE_RUNTIME_GROUP_SCHEMA')
    member=token(group['map_member'],re.compile(r'[A-Za-z0-9_.+-]{1,180}\.obj'))
    require(member in members,'PUBLIC_DUPLICATE_RUNTIME_MAP_MEMBER')
    candidates=[]
    for row in bounded(group['candidates'],128):
        require(set(row)=={'archive_index','header_offset','original_name_sha256','archive_name_sha256','object'},
                'PUBLIC_DUPLICATE_RUNTIME_CANDIDATE_SCHEMA')
        index=count(row['archive_index']);offset=count(row['header_offset']);obj=record(row['object'])
        require(index<archive_count and offset>=8 and obj['size']>0,'PUBLIC_DUPLICATE_RUNTIME_CANDIDATE_BOUNDS')
        candidates.append({'archive_index':index,'header_offset':offset,
            'original_name_sha256':hex64(row['original_name_sha256']),'archive_name_sha256':hex64(row['archive_name_sha256']),'object':obj})
    by_index={x['archive_index']:(x['object']['size'],x['object']['sha256']) for x in candidates}
    require(len(candidates)>1 and len(candidates)==len(by_index)==len({x['header_offset'] for x in candidates}) and
            list(by_index)==sorted(by_index),'PUBLIC_DUPLICATE_RUNTIME_CANDIDATE_SET')
    matches=[];resolved_indexes=set();unresolved=0
    for row in bounded(group['symbol_directory_matches'],20000):
        require(set(row)=={'symbol_sha256','candidate_archive_indices','outside_candidate_count'},'PUBLIC_DUPLICATE_RUNTIME_SYMBOL_SCHEMA')
        indices=[count(x) for x in bounded(row['candidate_archive_indices'],128)]
        outside=count(row['outside_candidate_count'])
        require(indices==sorted(set(indices)) and set(indices)<=set(by_index),'PUBLIC_DUPLICATE_RUNTIME_SYMBOL_INDEX')
        if indices and outside==0 and len({by_index[i] for i in indices})==1:resolved_indexes.update(indices)
        else:unresolved+=1
        matches.append({'symbol_sha256':hex64(row['symbol_sha256']),'candidate_archive_indices':indices,'outside_candidate_count':outside})
    mapped=count(group['mapped_symbol_count']);unparsed=count(group['unparsed_map_rows'])
    require(mapped==len(matches)==len({x['symbol_sha256'] for x in matches}) and
            count(group['unresolved_map_symbol_count'])==unresolved,'PUBLIC_DUPLICATE_RUNTIME_SYMBOL_COUNTS')
    if len(set(by_index.values()))==1:resolution='identical-object-bytes';selected=[]
    elif mapped and not unparsed and not unresolved:resolution='map-symbol-directory-membership';selected=sorted(resolved_indexes)
    else:resolution='distinct-same-archive-candidates-review-required';selected=[]
    require(group['resolution']==resolution and group['selected_archive_indices']==selected,'PUBLIC_DUPLICATE_RUNTIME_RESOLUTION')
    return {'map_member':member,'resolution':resolution,'candidates':candidates,
        'second_linker_member_sha256':hex64(group['second_linker_member_sha256']),'mapped_symbol_count':mapped,
        'unparsed_map_rows':unparsed,'unresolved_map_symbol_count':unresolved,
        'symbol_directory_matches':matches,'selected_archive_indices':selected}


def observed_link_inputs(value):
    require(set(value)=={'desktop','server'},'PUBLIC_LINK_INPUT_ROLE_SET')
    out={}
    for role,row in value.items():
        fields={'selected_installed_libraries','map_runtime_alias_bindings','unclassified_library_input_count',
                'input_path_count','raw_rsp','raw_verbose','rsp_input_path_count','verbose_search_count','verbose_search_unique_count'}
        require(set(row)==fields,'PUBLIC_LINK_INPUT_RECORD_SCHEMA')
        libraries=[observed_link_library(x) for x in bounded(row['selected_installed_libraries'],2000)]
        bindings=[]
        for index,item in enumerate(bounded(row['map_runtime_alias_bindings'],2000)):
            require(set(item)=={'alias','input','members','archive_membership'},'PUBLIC_LINK_RUNTIME_BINDING_SCHEMA')
            alias=token(item['alias']);selected=observed_link_library(item['input'])
            require(selected in libraries and selected['name'].removesuffix('.lib')==alias,'PUBLIC_LINK_RUNTIME_BINDING_MISMATCH')
            members=[token(x,re.compile(r'[A-Za-z0-9_.+-]{1,180}\.obj')) for x in bounded(item['members'],20000)]
            proof=item['archive_membership']
            require(isinstance(proof,dict) and set(proof)=={'index','member_count','matched_member_count','raw_listing','duplicate_groups'} and
                    count(proof['index'])==index and count(proof['matched_member_count'])==len(members)>0 and
                    count(proof['member_count'])>=len(members) and len(members)==len(set(members)),
                    'PUBLIC_RUNTIME_ARCHIVE_MEMBERSHIP_SCHEMA')
            groups=[observed_duplicate_group(group,members,proof['member_count'])
                    for group in bounded(proof['duplicate_groups'],20000)]
            require(len(groups)==len({row['map_member'] for row in groups}),'PUBLIC_DUPLICATE_RUNTIME_GROUP_REPEATED')
            archive={'index':index,'member_count':proof['member_count'],'matched_member_count':len(members),
                     'raw_listing':record(proof['raw_listing']),'duplicate_groups':groups}
            require(archive['raw_listing']['size']>0,'PUBLIC_RUNTIME_ARCHIVE_LISTING_EMPTY')
            bindings.append({'alias':alias,'input':selected,'members':members,'archive_membership':archive})
        rsp_count=count(row['rsp_input_path_count']);search_count=count(row['verbose_search_count'])
        unique_count=count(row['verbose_search_unique_count']);total=count(row['input_path_count'])
        raw_rsp=record(row['raw_rsp']);raw_verbose=record(row['raw_verbose'])
        require(rsp_count>0 and 0<unique_count<=search_count and total==rsp_count+search_count and
                raw_rsp['size']>0 and raw_verbose['size']>0,'PUBLIC_LINK_SEARCH_COUNT_SCHEMA')
        out[role]={'selected_installed_libraries':libraries,'map_runtime_alias_bindings':bindings,
            'unclassified_library_input_count':count(row['unclassified_library_input_count']),
            'input_path_count':total,'raw_rsp':raw_rsp,'raw_verbose':raw_verbose,'rsp_input_path_count':rsp_count,
            'verbose_search_count':search_count,'verbose_search_unique_count':unique_count}
    return out

def actual_map_runtime(path):
    if not path.is_file():return []
    rows=[]
    for line in regular(path).read_text(encoding='utf-8-sig').splitlines():
        # No raw map lines/address/path or unrelated private symbols leave host.
        for value in line.split():
            if re.fullmatch(r'(?i)(?:libcmt|libcmtd|libcpmt|libcpmtd|libvcruntime|libvcruntimed|libucrt|libucrtd|msvcrt|msvcrtd|msvcprt|vcruntime|ucrt|clang_rt[A-Za-z0-9_.-]*)(?:\.lib)?:[A-Za-z0-9_.+-]+\.obj',value):
                rows.append({'library_object':value,'line_sha256':sha_bytes(line.encode('utf-8'))})
    require(len(rows)<=20000,'RUNTIME_MAP_ROWS_LIMIT');return rows

def native_members(root):
    return archive_projection.validate(archive_projection.project(root))

def source_bound_bundle_facts(evidence,archive):
    path=evidence/'final_evidence_screen.stdout'
    if not path.is_file():return {}
    members={};expected=screen.exact_bundle_sources()
    for line in regular(path).read_text(encoding='utf-8-sig').splitlines():
        if not line.startswith('NOFFMPEG_SOURCE_BOUND_BUNDLE_MEMBER '):continue
        row=json.loads(line.split(' ',1)[1],object_pairs_hook=duplicate_free)
        require(set(row)=={'member','origin','gn_object','sdk_member','bundle_member','sdk_ordinal','bundle_ordinal','sdk_raw_name_sha256','bundle_raw_name_sha256','sha256','bytes'},'PUBLIC_SOURCE_BOUND_MEMBER_SCHEMA')
        member=token(row['member']);require(member in expected and member not in members and relative(row['origin'])==expected[member],'PUBLIC_SOURCE_BOUND_MEMBER_ORIGIN')
        name=screen.canonical_gn_object_path(row['gn_object'],member)
        for key in ('sdk_member','bundle_member'):require(relative(row[key]) in (member,name),'PUBLIC_SOURCE_BOUND_MEMBER_NAME')
        for key in ('sdk_raw_name_sha256','bundle_raw_name_sha256','sha256'):hex64(row[key])
        for key in ('sdk_ordinal','bundle_ordinal','bytes'):count(row[key])
        require(row['bytes']>0 and row['sdk_ordinal']<len(archive['rows']),'PUBLIC_SOURCE_BOUND_MEMBER_ORDINAL')
        actual=archive['rows'][row['sdk_ordinal']]
        require(not actual['redacted'] and actual['member']==member and actual['normalized_name']==name and actual['raw_name_sha256']==row['sdk_raw_name_sha256'] and actual['object']=={'size':row['bytes'],'sha256':row['sha256']} and actual['origins']==[row['origin']],'PUBLIC_SOURCE_BOUND_MEMBER_ARCHIVE_MISMATCH')
        members[member]=row
    # Partial proof can appear in a terminal diagnostic, never in the actual
    # successful map-bundle classification.
    return members

def staged_source_metadata(root):
    # This existing schema describes the original two media sources ONLY. The
    # sealed wrapper and renderer have their own digests among raw_evidence_records.
    path=root.parent/(root.name+'-source-stage')/'prepared/gain-baseline/stage-prov.json'
    if not path.is_file():return {}
    data=read_json(path);require(data.get('schema')==1,'STAGED_SOURCE_PROOF_SCHEMA')
    out={'schema':1,'sha256':sha(path),'source_commit':hex40(data['source_commit']),'patch_manifest_sha256':hex64(data['patch_manifest_sha256'])}
    for key in ('source_manifest_hashes','staged_manifest_hashes','source_crates_inventory','staged_crates_inventory'):
        values=data[key];require(isinstance(values,dict) and len(values)<=20000,'STAGED_SOURCE_INVENTORY_LIMIT')
        out[key]={relative(k):hex64(v) for k,v in sorted(values.items())}
    out['inherited_legal']=[{'name':token(x['name']),'revision':hex40(x['revision']),'url':public_url(x['url']),'sha256':hex64(x['sha256']),'path':relative(x['path'])} for x in bounded(data['inherited_legal'],1000)]
    rows=[]
    for p in bounded(data['path_packages'],2):
        item={'name':token(p['name']),'version':token(p['version']),'archive_sha256':hex64(p['archive_sha256']),'archive_path':relative(p['archive_path']),'path':relative(p['path'])}
        for key in ('original_files','patched_files','legal_files'):
            values=p[key];require(isinstance(values,dict) and len(values)<=1500,'STAGED_CRATE_INVENTORY_LIMIT')
            item[key]={relative(k):hex64(v) for k,v in sorted(values.items())}
        item['changed_files']=[{'path':relative(x['path']),'before_sha256':hex64(x['before_sha256']),'after_sha256':hex64(x['after_sha256'])} for x in bounded(p['changed_files'],1000)]
        rows.append(item)
    out['path_packages']=rows;return out

def actual_g722_protocol_metadata(evidence):
    path=evidence/'g722_protocol_metadata.json'
    if not path.is_file():return {}
    value=read_json(path)
    require(set(value)=={'status','source_pins','defined','undefined'} and value['status']=='exact-passive-static-protocol-data-only' and value['source_pins']==screen.G722_PROTOCOL_SOURCE_PINS,'PUBLIC_G722_PROTOCOL_METADATA_SCHEMA')
    expected=[{'raw':name,'member':screen.G722_PROTOCOL_DATA[name][0],'demangled':screen.G722_PROTOCOL_DATA[name][1],'origin':screen.G722_PROTOCOL_DATA[name][2]} for name in sorted(screen.G722_PROTOCOL_DATA)]
    require(len(value['defined'])==2 and all(row.get('kind') in screen.G722_DATA_SYMBOL_KINDS for row in value['defined']) and [{k:v for k,v in row.items() if k!='kind'} for row in value['defined']]==expected,'PUBLIC_G722_PROTOCOL_DATA_PROOF_MISMATCH')
    permitted=[{'raw':name,'member':row[0],'origin':row[1],'kind':'U'} for name,row in screen.G722_PROTOCOL_UNDEFINED.items()]
    require(value['undefined'] in ([],permitted),'PUBLIC_G722_PROTOCOL_UNDEFINED_PROOF_MISMATCH')
    out=dict(value,raw_evidence=file_record(path),bundle_members={})
    if (evidence/'final_evidence_screen.stdout').is_file():
        for line in regular(evidence/'final_evidence_screen.stdout').read_text(encoding='utf-8-sig').splitlines():
            match=re.fullmatch(r'NOFFMPEG_G722_PROTOCOL_BUNDLE_PROVEN member=([A-Za-z0-9_.-]+) sha256=([0-9a-f]{64})',line)
            if match:
                require(match[1] in screen.G722_PROTOCOL_MEMBERS and match[1] not in out['bundle_members'],'PUBLIC_G722_PROTOCOL_BUNDLE_OBJECT_MISMATCH')
                out['bundle_members'][match[1]]=match[2]
        if out['bundle_members']:require(set(out['bundle_members'])==screen.G722_PROTOCOL_MEMBERS,'PUBLIC_G722_PROTOCOL_BUNDLE_OBJECT_SET_INCOMPLETE')
    return out

def make_public_review(root,inventory_path,source,run_id,attempt,stage=None,source_project=None):
    print('PUBLIC_REVIEW_PROJECTION_STAGE inventory',flush=True)
    actual=read_json(inventory_path);evidence=root/'evidence';review_root=inventory_path.parent
    require(actual.get('checkout')==source['commit'],'REVIEW_CANDIDATE_COMMIT_MISMATCH')
    identity={'repository':REPO,'ref':builder.FINAL_REF,'commit':hex40(source['commit']),'tree':hex40(source['tree']),'run_id':token(str(run_id),re.compile(r'\d{1,20}')),'attempt':token(str(attempt),re.compile(r'1')),'cargo_lock_sha256':hex64(source['cargo_lock_sha256']),'product_version':token(source['product_version']),'feature_args':feature(source['feature_args'])}
    records={relative(k):record(v) for k,v in sorted(actual.get('evidence',{}).items())}
    exes={token(k):record(v) for k,v in sorted(actual.get('executables',{}).items())}
    require(set(exes)<={'relayhush-desktop.exe','relayhush-server.exe'},'UNREVIEWED_EXECUTABLE_RECORD')
    graphs={relative(k):{'sha256':hex64(v['sha256']),'targets':count(v['targets'])} for k,v in sorted(actual.get('actual_graphs',{}).items())}
    print('PUBLIC_REVIEW_PROJECTION_STAGE gn',flush=True)
    graph_info={'targets':[],'sources':[],'adjacent':[]}
    if 'gn-json' in records or (review_root/'gn-target-source-inventory.json').is_file():
        graph_info=verified_gn_rows(evidence,review_root,records,actual)
    print('PUBLIC_REVIEW_PROJECTION_STAGE toolchain',flush=True)
    toolchain={}
    if (evidence/'native_toolchain_observed.json').is_file():
        observed=read_json(evidence/'native_toolchain_observed.json')
        toolchain={'status':token(observed['status']),'msvc_linker':{'version':token(observed['msvc_linker']['version']),'sha256':hex64(observed['msvc_linker']['sha256'])},'rustc_commit':hex40(observed['rustc_commit']),'desktop_features':feature(observed['desktop_features']),'desktop_rustflags':brief(observed['desktop_rustflags']),'server_rustflags':brief(observed['server_rustflags']),'target':token(observed['target']),'inspectors':{token(k):hex64(v) for k,v in observed['inspector_sha256'].items()}}
        for field in ('msvc_dumpbin_sha256','clang_sha256','ninja_sha256','gn_sha256'):toolchain[field]=hex64(observed[field])
        if 'msvc_installation' in observed:
            import msvc_license_identity as legal
            toolchain['msvc_installation']=legal.checked(observed['msvc_installation'])
        if 'link_inputs' in observed:toolchain['link_inputs']=observed_link_inputs(observed['link_inputs'])
    print('PUBLIC_REVIEW_PROJECTION_STAGE runtime',flush=True)
    runtime={}
    if (evidence/'package_runtime_acceptance.json').is_file():
        raw=read_json(evidence/'package_runtime_acceptance.json')
        runtime={'status':token(raw['status']),'executables':{token(k):record(v) for k,v in raw['executables'].items()},'checks':{token(k):{'status':token(v['status']),'evidence':brief(v['evidence'])} for k,v in raw['checks'].items()},'raw':file_record(evidence/'package_runtime_acceptance.json')}
    stages={}
    if stage is not None and stage.is_dir():
        manifest=read_json(stage/'PACKAGE-MANIFEST.json')
        files=manifest['files'];require(isinstance(files,dict) and len(files)<=10000,'PUBLIC_STAGE_FILE_LIMIT')
        stages={relative(k):record(v) for k,v in sorted(files.items())};stages['PACKAGE-MANIFEST.json']=file_record(stage/'PACKAGE-MANIFEST.json')
    # Only own canonical structured schema; never dump collector raw inventory or logs.
    bundle={}
    if (evidence/'final_evidence_screen.stdout').is_file():
        for line in regular(evidence/'final_evidence_screen.stdout').read_text(encoding='utf-8-sig').splitlines():
            match=re.fullmatch(r'NOFFMPEG_MAP_BUNDLE_PROVEN alias=(libwebrtc_sys-[0-9a-f]{16}) unique_codec_vendor_sha256=([0-9a-f]{64})',line)
            if match:
                require(not bundle,'DUPLICATE_BUNDLE_PROOF');bundle={'alias':match[1],'codec_vendor_object_sha256':match[2],'raw_signatures':list(screen.CODEC_LIST_DEMANGLED),'demangled_signatures':screen.CODEC_LIST_DEMANGLED,'map_local_signature':screen.LOCAL_CODEC_MAP_SYMBOL,'map_local_demangled':screen.LOCAL_CODEC_MAP_DEMANGLED}
    print('PUBLIC_REVIEW_PROJECTION_STAGE archive',flush=True)
    archive=native_members(root)
    if bundle:
        # Keep factual output available on a terminal incomplete diagnostic;
        # never treat a missing full archive/selected-member binding as a
        # complete review. Source/text reconstruction requires this proof.
        try:
            details=source_bound_bundle_facts(evidence,archive)
            require(set(details)==set(screen.exact_bundle_sources()) and details['codec_vendor.obj']['sha256']==bundle['codec_vendor_object_sha256'],'PUBLIC_SOURCE_BOUND_MEMBER_PROOF_INCOMPLETE')
            bundle['source_bound_members']=details
        except (RendezvousError,screen.ReviewError,ValueError,KeyError):
            bundle={}
            print('PUBLIC_SOURCE_BOUND_MEMBER_PROJECTION_BLOCKED',flush=True)
    print('PUBLIC_REVIEW_PROJECTION_STAGE pe-and-dlls',flush=True)
    require(set(actual.get('dlls',{}))<={'desktop','server'},'INVALID_DLL_ROLE')
    dlls={}
    for role,dep,imp in [('desktop','pe_dependents.stdout','pe_imports.stdout'),('server','server_dependents.stdout','server_imports.stdout')]:
        if (evidence/dep).is_file() and (evidence/imp).is_file():
            text=regular(evidence/dep).read_text(encoding='utf-8-sig')+'\n'+regular(evidence/imp).read_text(encoding='utf-8-sig')
            names=sorted({x.lower() for x in re.findall(r'(?i)\b[A-Za-z0-9_.-]+\.dll\b',text)})
            if role in actual.get('dlls',{}):require(names==actual['dlls'][role],'ACTUAL_PE_IMPORT_INVENTORY_MISMATCH')
            dlls[role]=names
    reference={}
    if source_project is not None:
        base=source_project/'tools/native-notices/native-source-notice-reference.json'
        if base.is_file():
            reference={'base_reference_sha256':sha(regular(base)),'native_notices_canonical_sha256':sha_bytes(json.dumps(actual.get('native_notices',[]),sort_keys=True,separators=(',',':')).encode()),'gn_target_source_inventory_sha256':hex64(actual['gn_target_source_inventory_sha256']) if actual.get('gn_target_source_inventory_sha256') else None,'generated_license_sha256':records.get('sdk/LICENSE.md',{}).get('sha256')}
    print('PUBLIC_REVIEW_PROJECTION_STAGE rust',flush=True)
    rust=package_rows(actual.get('rust_inventory',{}));cargo={role:cargo_artifacts(actual.get(role+'_artifacts',{})) for role in ('desktop','server')}
    print('PUBLIC_REVIEW_PROJECTION_STAGE native-notices-and-staged-source',flush=True)
    notices=native_notices(actual.get('native_notices',[]));staged=staged_source_metadata(root)
    print('PUBLIC_REVIEW_PROJECTION_STAGE scoped-symbols',flush=True)
    symbols={name:scoped_symbols(evidence/file,'map' if 'map' in name else name) for name,file in (('defined','archive_symbols.stdout'),('undefined','archive_undefined_symbols.stdout'),('demangled','archive_demangled_symbols.stdout'),('desktop-map','relayhush-desktop.map'),('server-map','server.map'))}
    print('PUBLIC_REVIEW_PROJECTION_STAGE runtime-map-and-protocol',flush=True)
    protocol=actual_g722_protocol_metadata(evidence);maps={'desktop':actual_map_runtime(evidence/'relayhush-desktop.map'),'server':actual_map_runtime(evidence/'server.map')}
    return {'schema':1,'status':'public-factual-evidence-not-approval','candidate':identity,
      'inventory_sha256':sha(inventory_path),'candidate_executables':exes,'raw_evidence_records':records,
      'hard_blocker_count':len(actual.get('hard_blockers',[])),'hard_blocker_rows':blocker_rows(actual.get('hard_blockers',[])),'review_decisions':[token(v,re.compile(r'[A-Za-z0-9_.:+/-]{1,320}')) for v in bounded(actual.get('review_decisions',[]),10000)],
      'graphs':graphs,'native_reference':reference,'gn':graph_info,'native_notice_headings':[token(x) for x in bounded(actual.get('generated_notice_headings',[]),1000)],'native_notices':notices,
      'staged_source_proof':staged,'source_pins':{'sdk':builder.SDK_SHA,'webrtc':builder.WEBRTC_SHA,'depot_tools':builder.DEPOT_SHA,'gn':builder.GN_REV,'g722_patch_sha256':builder.G722_PATCH_SHA,'deps':{relative(k):hex40(v) for k,v in builder.PINNED_DEPS.items()}},
      'rust':rust,'cargo_artifacts':cargo,
      'archive':archive,'scoped_symbols':symbols,
      'codec_list_source_sha256':screen.CODEC_LIST_SOURCES,'codec_bundle_proof':bundle,'g722_protocol_metadata':protocol,'toolchain':toolchain,'map_runtime':maps,
      'dlls':{role:[token(x,re.compile(r'[A-Za-z0-9_.-]{1,180}\.dll')) for x in bounded(values,1000)] for role,values in dlls.items()},'runtime':runtime,'private_stage_manifest':stages}

def validate_public_json(path):
    raw=regular(path).read_bytes();require(0<len(raw)<=MAX_JSON and raw==json_bytes(json.loads(raw.decode('ascii'),object_pairs_hook=duplicate_free)),'PUBLIC_EVIDENCE_NOT_CANONICAL_JSON')
    value=json.loads(raw);require(set(value)=={'schema','status','candidate','inventory_sha256','candidate_executables','raw_evidence_records','hard_blocker_count','hard_blocker_rows','review_decisions','graphs','native_reference','gn','native_notice_headings','native_notices','staged_source_proof','source_pins','rust','cargo_artifacts','archive','scoped_symbols','codec_list_source_sha256','codec_bundle_proof','g722_protocol_metadata','toolchain','map_runtime','dlls','runtime','private_stage_manifest'},'PUBLIC_EVIDENCE_SCHEMA')
    require(value['schema']==1 and value['status']=='public-factual-evidence-not-approval','PUBLIC_EVIDENCE_STATUS')
    archive_projection.validate(value['archive'])
    # Last defense: canonical ASCII JSON cannot contain binary signature/body
    # or secret-bearing absolute Windows paths. Every row was typed above.
    require(not re.search(rb'(?i)(?:[a-z]:\\\\|-----BEGIN [A-Z ]*PRIVATE KEY|gh[pousr]_[a-z0-9]{20,}|github_pat_[a-z0-9_]{20,}|Bearer [a-z0-9_.-]{20,})',raw),'PUBLIC_EVIDENCE_SENSITIVE_PATTERN')
    return value

class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args,**kwargs):raise RendezvousError('GITHUB_API_REDIRECT_REFUSED')

def github_json(path,*,absent=False,maximum=8*1024*1024):
    # Only the single exact public GitHub repository API, no arbitrary URL,
    # redirect, query endpoints or credential-bearing response bodies/logs.
    require(path.startswith('/repos/'+REPO+'/') and not re.search(r'[\r\n\\#]',path),'UNREVIEWED_GITHUB_API_PATH')
    opener=build_opener(ProxyHandler({}),NoRedirect())
    headers={'Accept':'application/vnd.github+json','User-Agent':'relayhush-final-source-review','X-GitHub-Api-Version':'2022-11-28'}
    gh=os.environ.get('GH_TOKEN')
    if gh:headers['Authorization']='Bearer '+gh
    try:
        with opener.open(Request('https://api.github.com'+path,headers=headers),timeout=15) as result:
            raw=result.read(maximum+1)
            require(len(raw)<=maximum,'GITHUB_API_RESPONSE_LIMIT')
            return json.loads(raw.decode('utf-8'),object_pairs_hook=duplicate_free)
    except HTTPError as exc:
        if absent and exc.code==404:return None
        raise RendezvousError('GITHUB_API_REFUSED_'+str(exc.code))

def ref_commit(ref=REVIEW_REF):
    require(ref in (REVIEW_REF,REFERENCE_REF),'UNREVIEWED_REVIEW_LANE')
    branch=ref.rsplit('/',1)[1]
    data=github_json('/repos/'+REPO+'/git/ref/heads/'+branch,absent=True)
    if data is None:return None
    require(data.get('ref')==ref and data.get('object',{}).get('type')=='commit','REVIEW_REF_OBJECT_MISMATCH')
    commit=hex40(data['object']['sha'])
    env=builder.clean_env(os.environ)
    result=subprocess.run(['git','ls-remote','--refs','https://github.com/'+REPO+'.git',ref],env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=20)
    require(result.returncode==0 and result.stdout.decode().strip()==commit+'\t'+ref,'REVIEW_REF_GIT_API_CORROBORATION_FAILED')
    return commit

def github_file(commit,path,maximum):
    hex40(commit);relative(path)
    data=github_json('/repos/'+REPO+'/contents/'+quote(path,safe='/')+'?ref='+commit,maximum=max(2*maximum,4096))
    require(data.get('type')=='file' and data.get('path')==path and data.get('encoding')=='base64' and count(data['size'])<=maximum,'REVIEW_SOURCE_FILE_INACCESSIBLE')
    try:raw=base64.b64decode(data['content'],validate=False)
    except (ValueError,TypeError):raise RendezvousError('REVIEW_SOURCE_CONTENT_INVALID')
    require(len(raw)==data['size'] and hashlib.sha1(('blob '+str(len(raw))+'\0').encode()+raw).hexdigest()==hex40(data['sha']),'REVIEW_SOURCE_GIT_BLOB_MISMATCH')
    return raw

def proof_path(name):
    if name in CORE_REVIEW_FILES:return name
    relative(name);require(name.startswith('proofs/') and PurePosixPath(name).suffix in {'.json','.txt','.md'},'UNREVIEWED_PROOF_FILE_TYPE')
    return name

def proof_text(raw,name):
    require(0<len(raw)<=MAX_PROOF and b'\x00' not in raw and not raw.startswith((b'MZ',b'PK\x03\x04',b'!<arch>',b'\x7fELF')),'BINARY_OR_OVERSIZED_PROOF_REFUSED')
    value=raw.decode('utf-8')
    require(not re.search(r'(?i)-----BEGIN [A-Z ]*PRIVATE KEY|AGE-SECRET-KEY-(?:PQ-)?1|gh[pousr]_[a-z0-9]{20,}|github_pat_[a-z0-9_]{20,}|Bearer [a-z0-9_.-]{20,}',value),'SENSITIVE_REVIEW_PROOF_REFUSED')
    if name.endswith('.json'):json.loads(value,object_pairs_hook=duplicate_free)
    return raw

def validate_review_record(value,public=None):
    required={'schema','status','candidate','public_evidence_sha256','inventory_sha256','candidate_executables','package_manifest','files'}
    require(isinstance(value,dict) and set(value)==required and value['schema']==1 and value['status']=='independent-review-submitted','REVIEW_RECORD_SCHEMA')
    identity=value['candidate']
    require(isinstance(identity,dict) and set(identity)=={'repository','ref','commit','tree','run_id','attempt','cargo_lock_sha256','product_version','feature_args'},'REVIEW_CANDIDATE_SCHEMA')
    require(identity['repository']==REPO and identity['ref']==builder.FINAL_REF and identity['attempt']=='1' and identity['product_version']=='0.2.0' and identity['feature_args']==builder.FINAL_FEATURE_ARGS,'REVIEW_SCOPE_MISMATCH')
    for field in ('commit','tree'):hex40(identity[field])
    hex64(identity['cargo_lock_sha256']);token(identity['run_id'],re.compile(r'\d{1,20}'))
    hex64(value['inventory_sha256']);hex64(value['public_evidence_sha256'])
    require(set(value['candidate_executables'])=={'relayhush-desktop.exe','relayhush-server.exe'},'REVIEW_EXECUTABLE_SET_MISMATCH')
    for row in value['candidate_executables'].values():record(row)
    manifest=value['package_manifest'];require(isinstance(manifest,dict) and 2<len(manifest)<=10000 and 'PACKAGE-MANIFEST.json' in manifest,'REVIEW_EXACT_STAGE_REQUIRED')
    for name,row in manifest.items():relative(name);record(row)
    files=value['files'];require(isinstance(files,dict) and CORE_REVIEW_FILES<=set(files) and len(files)<=MAX_PROOFS,'REVIEW_PROOF_FILE_SET')
    for name,row in files.items():proof_path(name);record(row);require(row['size']<=MAX_PROOF,'REVIEW_PROOF_TOO_LARGE')
    if public is not None:
        require(value['candidate']==public['candidate'] and value['inventory_sha256']==public['inventory_sha256'] and value['candidate_executables']==public['candidate_executables'] and value['package_manifest']==public['private_stage_manifest'],'REVIEW_CANDIDATE_DIGEST_OR_STAGE_MISMATCH')
        require(not public['hard_blocker_count'] and public['runtime'].get('status')=='actual-exact-candidate-passed','REVIEW_CANNOT_OVERRIDE_ACTUAL_BLOCKERS')
    return value

def review_files_local(directory,value):
    names={path.relative_to(directory).as_posix() for path in directory.rglob('*') if path.is_file()}
    require(names==set(value['files'])|{RECORD},'UNEXPECTED_REVIEW_SOURCE_FILES')
    for name,expected in value['files'].items():
        path=regular(directory/Path(proof_path(name)));raw=proof_text(path.read_bytes(),name)
        require(record(expected)=={'size':len(raw),'sha256':sha_bytes(raw)},'REVIEW_PROOF_HASH_MISMATCH')

def verify_attestation(project,record_path,commit,run_id,*,ref=REVIEW_REF,workflow=REVIEW_WORKFLOW):
    require((ref,workflow) in ((REVIEW_REF,REVIEW_WORKFLOW),(REFERENCE_REF,REFERENCE_WORKFLOW)),'UNREVIEWED_ATTESTATION_LANE')
    # Owner-maintained Git data API generates unsigned commits, so a GitHub
    # Verified-commit badge cannot be a legitimate dependency here. Require
    # exact public GitHub Actions keyless Sigstore provenance for this record.
    env=builder.clean_env(os.environ)
    if os.environ.get('GH_TOKEN'):env['GH_TOKEN']=os.environ['GH_TOKEN']
    command=['gh','attestation','verify',str(record_path),'--repo',REPO,'--cert-identity','https://github.com/'+REPO+'/'+workflow+'@'+ref,'--source-ref',ref,'--source-digest',commit,'--signer-digest',commit,'--cert-oidc-issuer','https://token.actions.githubusercontent.com','--predicate-type','https://slsa.dev/provenance/v1','--deny-self-hosted-runners','--format','json']
    proc=subprocess.run(command,cwd=project,env=env,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=90)
    require(proc.returncode==0 and len(proc.stdout)<=2*1024*1024,'REVIEW_KEYLESS_ATTESTATION_VERIFICATION_FAILED')
    values=json.loads(proc.stdout.decode(),object_pairs_hook=duplicate_free)
    require(isinstance(values,list),'REVIEW_ATTESTATION_FORMAT')
    digest=sha(record_path)
    for result in values:
        v=result.get('verificationResult',{});c=v.get('signature',{}).get('certificate',{});statement=v.get('statement',{})
        # These are verified certificate/subject fields, not mutable predicate claims.
        if (c.get('sourceRepositoryIdentifier')==REPO_ID and c.get('sourceRepositoryOwnerIdentifier')==OWNER_ID
            and c.get('buildTrigger')=='push' and c.get('runnerEnvironment')=='github-hosted'
            and c.get('sourceRepositoryVisibilityAtSigning')=='public'
            and any(t.get('type')=='Tlog' for t in v.get('verifiedTimestamps',[]))
            and statement.get('predicateType')=='https://slsa.dev/provenance/v1'
            and any(row.get('digest',{}).get('sha256')==digest for row in statement.get('subject',[]))):
            invocation=c.get('runInvocationURI')
            require(invocation=='https://github.com/'+REPO+'/actions/runs/'+str(run_id)+'/attempts/1','REVIEW_ATTESTATION_RUN_ID_MISMATCH')
            return True
    raise RendezvousError('REVIEW_ATTESTED_IDENTITY_FIELDS_MISMATCH')

def review_run(commit,*,ref=REVIEW_REF,workflow=REVIEW_WORKFLOW):
    require((ref,workflow) in ((REVIEW_REF,REVIEW_WORKFLOW),(REFERENCE_REF,REFERENCE_WORKFLOW)),'UNREVIEWED_RUN_LANE')
    branch=ref.rsplit('/',1)[1]
    # Read-only GitHub Actions run data corroborates owner-selected first push,
    # exact source SHA and exact workflow. No review predicate self-assertion.
    data=github_json('/repos/'+REPO+'/actions/workflows/'+PurePosixPath(workflow).name+'/runs?head_sha='+commit+'&event=push',absent=True)
    if data is None:return None
    runs=data.get('workflow_runs',[])
    if not runs:return None
    require(len(runs)==1,'REVIEW_MULTIPLE_RUNS_REFUSED')
    run=runs[0]
    require(run.get('head_sha')==commit and run.get('head_branch')==branch and run.get('event')=='push' and run.get('run_attempt')==1 and run.get('actor',{}).get('login')==OWNER and str(run.get('head_repository',{}).get('id'))==REPO_ID,'REVIEW_RUN_ACTOR_OR_SCOPE_MISMATCH')
    if run.get('status')!='completed':return None
    require(run.get('conclusion')=='success','REVIEW_WORKFLOW_DID_NOT_PASS')
    return count(run['id'])

def wait_for_review(project,public_path,private_root,deadline,*,updated_public=None):
    initial=validate_public_json(public_path);digest=sha(public_path)
    public=updated_public if updated_public is not None else initial
    require(public['candidate']==initial['candidate'] and public['candidate_executables']==initial['candidate_executables'],'POST_REFERENCE_CANDIDATE_CHANGED')
    require(not public['hard_blocker_count'] and public['runtime'].get('status')=='actual-exact-candidate-passed' and bool(public['private_stage_manifest']) and public['archive'].get('complete') is True and not public['archive'].get('redacted_count',0),'REVIEW_ACTUAL_BLOCKERS_OR_STAGE_NOT_READY')
    require(not private_root.exists(),'REVIEW_PRIVATE_DIR_EXISTS');private_root.mkdir()
    observed=None
    while time.monotonic()<deadline:
        try:
            commit=ref_commit()
            if commit is not None:
                require(observed in (None,commit),'REVIEW_REF_MUTATED_AFTER_FIRST_OBSERVATION')
                observed=commit
                run_id=review_run(commit)
                if run_id is not None:
                    # Signer workflow and validator bytes must exactly match
                    # the frozen candidate's approved source protocol. Never
                    # check out, import or execute the review-ref source tree.
                    for name in (REVIEW_WORKFLOW,REVIEW_SCRIPT):
                        require(github_file(commit,name,MAX_RECORD)==regular(project/Path(name)).read_bytes(),'REVIEW_SIGNER_SOURCE_CHANGED')
                    raw=github_file(commit,REVIEW_DIR+'/'+RECORD,MAX_RECORD);proof_text(raw,RECORD)
                    value=validate_review_record(json.loads(raw.decode(),object_pairs_hook=duplicate_free),public)
                    require(value['public_evidence_sha256']==digest,'REVIEW_PUBLIC_EVIDENCE_DIGEST_MISMATCH')
                    record_path=private_root/RECORD;record_path.write_bytes(raw)
                    verify_attestation(project,record_path,commit,run_id)
                    require(ref_commit()==commit,'REVIEW_REF_MUTATED_AFTER_ATTESTATION')
                    for name,expected in value['files'].items():
                        raw=proof_text(github_file(commit,REVIEW_DIR+'/'+proof_path(name),MAX_PROOF),name)
                        require({'size':len(raw),'sha256':sha_bytes(raw)}==expected,'REVIEW_PROOF_DIGEST_MISMATCH')
                        output=private_root/Path(name);output.parent.mkdir(parents=True,exist_ok=True)
                        with output.open('xb') as f:f.write(raw)
                    review_files_local(private_root,value)
                    require(ref_commit()==commit,'REVIEW_REF_MUTATED_DURING_DOWNLOAD')
                    print('FINAL_REVIEW_RECORD_KEYLESS_VERIFIED commit='+commit+' run_id='+str(run_id)+' record_sha256='+sha(record_path),flush=True)
                    return value
        except (URLError,TimeoutError,ConnectionError):
            # Bounded transient network failure, no secret-bearing diagnostics.
            pass
        time.sleep(max(0,min(20,deadline-time.monotonic())))
    raise RendezvousError('REVIEW_TIMEOUT_NO_APPROVAL')

def signer_validate(project,expected):
    require(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted' and os.environ.get('GITHUB_REPOSITORY')==REPO and os.environ.get('GITHUB_REF')==REVIEW_REF and os.environ.get('GITHUB_ACTOR')==OWNER and os.environ.get('GITHUB_RUN_ATTEMPT')=='1' and os.environ.get('GITHUB_EVENT_NAME')=='push' and os.environ.get('GITHUB_SHA')==expected,'REVIEW_SIGNER_SCOPE_REFUSED')
    event=read_json(Path(os.environ['GITHUB_EVENT_PATH']).resolve(),MAX_RECORD)
    require(event.get('ref')==REVIEW_REF and event.get('before')=='0'*40 and event.get('after')==expected and event.get('created') is True and event.get('forced') is False and event.get('deleted') is False,'REVIEW_SIGNER_FIRST_CREATION_ONLY')
    head=subprocess.check_output(['git','-C',str(project),'rev-parse','HEAD'],timeout=30).decode().strip()
    require(head==hex40(expected),'REVIEW_SIGNER_CHECKOUT_MISMATCH')
    directory=(project/REVIEW_DIR).resolve();value=validate_review_record(read_json(directory/RECORD,MAX_RECORD))
    review_files_local(directory,value)
    # Optional transfer approval is still separate from legal review. If
    # supplied, ensure the owner proof matches the pre-bound exact source pin
    # before attesting any final record. No private identity can be submitted.
    import restricted_member_transfer as transfer
    if transfer.AUTH_PROOF in value['files']:
        require(transfer.load_bound_authorization(value,directory) is not None,'REVIEW_TRANSFER_OWNER_PROOF_MISSING')
    print('REVIEW_SOURCE_RECORD_SCHEMA_PASSED sha256='+sha(directory/RECORD)+'; attestation authenticates source-only record, not automatic legal approval',flush=True)

def reference_proof_path(name):
    if name in {'native-reference-review.json','component-dispositions.json','native_toolchain_provenance.json'}:return name
    relative(name);require(name.startswith('toolchain-notices/') and PurePosixPath(name).suffix in {'.json','.txt','.md'},'UNREVIEWED_REFERENCE_PROOF_FILE_TYPE')
    return name

def validate_reference_record(value,public,public_digest,material_digest):
    required={'schema','status','candidate','public_evidence_sha256','review_material_manifest_sha256','initial_inventory_sha256','candidate_executables','sdk_archive','files'}
    require(isinstance(value,dict) and set(value)==required and value['schema']==2 and value['status']=='independent-native-reference-and-toolchain-submitted','REFERENCE_DELTA_RECORD_SCHEMA')
    require(value['candidate']==public['candidate'] and value['public_evidence_sha256']==public_digest and value['review_material_manifest_sha256']==material_digest and value['initial_inventory_sha256']==public['inventory_sha256'] and value['candidate_executables']==public['candidate_executables'] and value['sdk_archive']==public['raw_evidence_records'].get('sdk/lib/webrtc.lib'),'REFERENCE_DELTA_CANDIDATE_MISMATCH')
    require(set(value['candidate_executables'])=={'relayhush-desktop.exe','relayhush-server.exe'},'REFERENCE_DELTA_EXACT_PE_SET')
    for row in value['candidate_executables'].values():record(row)
    record(value['sdk_archive']);hex64(value['initial_inventory_sha256']);hex64(value['public_evidence_sha256']);hex64(value['review_material_manifest_sha256'])
    require({'native-reference-review.json','component-dispositions.json','native_toolchain_provenance.json'}<=set(value['files']) and 4<=len(value['files'])<=MAX_PROOFS,'REFERENCE_DELTA_FILE_SET')
    for name,row in value['files'].items():reference_proof_path(name);record(row);require(row['size']<=MAX_PROOF,'REFERENCE_DELTA_FILE_SIZE')
    return value

def validate_reference_delta(delta,public):
    keys={'schema','status','reviewer','review_record','source_commit','run_id','run_attempt','initial_inventory_sha256','base_reference_sha256','removed_components','no_g722_patch_sha256','graphs','generated_notice_headings','generated_license_sha256','gn_target_source_inventory_sha256','native_notices_canonical_sha256','sdk_archive','executables'}
    require(isinstance(delta,dict) and set(delta)==keys and delta['schema']==1 and delta['status']=='independently-reviewed-native-reference-delta','NATIVE_REFERENCE_DELTA_SCHEMA')
    candidate=public['candidate'];ref=public['native_reference']
    require(delta['source_commit']==candidate['commit'] and delta['run_id']==candidate['run_id'] and delta['run_attempt']==candidate['attempt'] and delta['initial_inventory_sha256']==public['inventory_sha256'] and delta['removed_components']==['g722'] and delta['no_g722_patch_sha256']==builder.G722_PATCH_SHA,'NATIVE_REFERENCE_DELTA_SCOPE_MISMATCH')
    require(delta['base_reference_sha256']==ref['base_reference_sha256'] and delta['generated_license_sha256']==ref['generated_license_sha256'] and delta['gn_target_source_inventory_sha256']==ref['gn_target_source_inventory_sha256'] and delta['native_notices_canonical_sha256']==ref['native_notices_canonical_sha256'],'NATIVE_REFERENCE_DELTA_NOTICE_MISMATCH')
    require(delta['graphs']==public['graphs'] and delta['generated_notice_headings']==public['native_notice_headings'] and delta['sdk_archive']==public['raw_evidence_records']['sdk/lib/webrtc.lib'] and delta['executables']==public['candidate_executables'],'NATIVE_REFERENCE_DELTA_ACTUAL_EVIDENCE_MISMATCH')
    require('g722' not in [x.lower() for x in delta['generated_notice_headings']] and bool(delta['reviewer']) and bool(delta['review_record']),'NATIVE_REFERENCE_DELTA_REVIEW_MISSING')
    return delta

def wait_for_reference_review(project,public_path,private_root,deadline,material_digest):
    public=validate_public_json(public_path);digest=sha(public_path)
    require(not private_root.exists() and public['native_reference'] and set(public['candidate_executables'])=={'relayhush-desktop.exe','relayhush-server.exe'} and 'sdk/lib/webrtc.lib' in public['raw_evidence_records'] and public['archive'].get('complete') is True,'REFERENCE_DELTA_RUN_PREREQUISITES')
    private_root.mkdir();observed=None
    while time.monotonic()<deadline:
        try:
            commit=ref_commit(REFERENCE_REF)
            if commit is not None:
                require(observed in (None,commit),'REFERENCE_DELTA_REF_MUTATED')
                observed=commit
                run_id=review_run(commit,ref=REFERENCE_REF,workflow=REFERENCE_WORKFLOW)
                if run_id is not None:
                    for name in (REFERENCE_WORKFLOW,REVIEW_SCRIPT):
                        require(github_file(commit,name,MAX_RECORD)==regular(project/Path(name)).read_bytes(),'REFERENCE_SIGNER_SOURCE_CHANGED')
                    raw=proof_text(github_file(commit,REFERENCE_DIR+'/'+REFERENCE_RECORD,MAX_RECORD),REFERENCE_RECORD)
                    value=validate_reference_record(json.loads(raw.decode(),object_pairs_hook=duplicate_free),public,digest,material_digest)
                    record_path=private_root/REFERENCE_RECORD;record_path.write_bytes(raw)
                    verify_attestation(project,record_path,commit,run_id,ref=REFERENCE_REF,workflow=REFERENCE_WORKFLOW)
                    require(ref_commit(REFERENCE_REF)==commit,'REFERENCE_DELTA_REF_MUTATED_AFTER_ATTESTATION')
                    for name,expected in value['files'].items():
                        raw=proof_text(github_file(commit,REFERENCE_DIR+'/'+name,MAX_PROOF),name)
                        require({'size':len(raw),'sha256':sha_bytes(raw)}==expected,'REFERENCE_DELTA_PROOF_HASH_MISMATCH')
                        output=private_root/Path(reference_proof_path(name))
                        output.parent.mkdir(parents=True,exist_ok=True)
                        with output.open('xb') as f:f.write(raw)
                    delta_path=private_root/'native-reference-review.json'
                    validate_reference_delta(read_json(delta_path,MAX_PROOF),public)
                    require(ref_commit(REFERENCE_REF)==commit,'REFERENCE_DELTA_REF_MUTATED_DURING_DOWNLOAD')
                    print('FINAL_NATIVE_REFERENCE_RECORD_KEYLESS_VERIFIED commit='+commit+' run_id='+str(run_id)+' delta_sha256='+sha(delta_path)+'; factual pin replacement only, not package approval',flush=True)
                    return {'commit':commit,'run_id':run_id,'delta':delta_path,'dispositions':regular(private_root/'component-dispositions.json'),'toolchain_root':private_root}
        except (URLError,TimeoutError,ConnectionError):pass
        time.sleep(max(0,min(20,deadline-time.monotonic())))
    raise RendezvousError('REFERENCE_DELTA_TIMEOUT_NO_REVIEW')

def validate_public_file_from_private(path):
    # Reconstruct the entire exact typed object from private source evidence
    # immediately before the single-file artifact action, not merely a
    # top-level schema or an editable local boolean.
    require(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('RUNNER_ENVIRONMENT')=='github-hosted' and os.environ.get('GITHUB_REPOSITORY')==REPO and os.environ.get('GITHUB_REF')==builder.FINAL_REF and os.environ.get('GITHUB_RUN_ATTEMPT')=='1','PUBLIC_EXPORT_HOST_SCOPE')
    project=Path(os.environ['GITHUB_WORKSPACE']).resolve();run_id=token(os.environ['GITHUB_RUN_ID'],re.compile(r'\d{1,20}'))
    root=project.parent/('rh-nf-'+run_id);expected=root/'public-review/review-evidence.json'
    require(path==expected and regular(path) and list(path.parent.iterdir())==[path],'PUBLIC_EXPORT_EXACT_SINGLE_FILE')
    source=read_json(root/'evidence/final_project_identity.json');inventory=regular(root.parent/(root.name+'-private-review')/'candidate-inventory.json')
    stage=root/'private-package-stage';stage=stage if stage.is_dir() else None
    rebuilt=make_public_review(root,inventory,source,run_id,'1',stage,source_project=project)
    require(path.read_bytes()==json_bytes(rebuilt) and file_record(path)==read_json(root/'evidence/public_review_export.json'),'PUBLIC_EXPORT_RECONSTRUCTION_MISMATCH')
    return validate_public_json(path)

def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('mode',choices=('validate-signer','validate-public'));parser.add_argument('--path',type=Path,required=True);parser.add_argument('--expected-sha')
    args=parser.parse_args()
    try:
        if args.mode=='validate-signer':signer_validate(args.path.resolve(),args.expected_sha)
        else:
            validate_public_file_from_private(args.path.resolve())
        return 0
    except (RendezvousError,OSError,ValueError,KeyError,subprocess.SubprocessError):
        print('REVIEW_SOURCE_OR_EVIDENCE_VALIDATION_BLOCKED',flush=True);return 1
if __name__=='__main__':raise SystemExit(main())
