#!/usr/bin/env python3
"""Isolated source-review signer preflight: validate data only, no code imports from checkout."""
import argparse,hashlib,json,os,re,subprocess
from pathlib import Path,PurePosixPath

REPO='paintdrip/relayhush';OWNER='paintdrip';REF='refs/heads/media-native-rights-review-20261230-r2'
CANDIDATE_REF='refs/heads/media-native-rights-final-20261230-r2'
REFERENCE_REF='refs/heads/media-native-rights-reference-20261230-r2'
REFERENCE_DIR='tools/native-notices/native-reference-rendezvous'
REVIEW_DIR='tools/native-notices/review-rendezvous'
CORE={'review.json','expected-graph.json','component-dispositions.json','proofs/installer-toolchain-review.json','proofs/approved-native-installer.json'}
MAX=1024*1024

def require(c):
    if not c:raise ValueError('review signer contract refused')

def pairs(values):
    out={}
    for k,v in values:require(k not in out);out[k]=v
    return out

def relative(name):
    require(isinstance(name,str) and re.fullmatch(r'[A-Za-z0-9_.+@/-]{1,320}',name))
    p=PurePosixPath(name);require(not p.is_absolute() and p.as_posix()==name and '..' not in p.parts)
    return name

def hexstr(value,length):require(isinstance(value,str) and re.fullmatch('[a-f0-9]{'+str(length)+'}',value))
def record(row):
    require(isinstance(row,dict) and set(row)=={'size','sha256'} and type(row['size']) is int and 0<=row['size']<=1000000000000);hexstr(row['sha256'],64)

def text(path):
    require(path.is_file() and path.resolve()==path and 0<path.stat().st_size<=MAX)
    raw=path.read_bytes();require(b'\x00' not in raw and not raw.startswith((b'MZ',b'PK\x03\x04',b'!<arch>',b'\x7fELF')))
    value=raw.decode('utf-8')
    require(not re.search(r'(?i)-----BEGIN [A-Z ]*PRIVATE KEY|gh[pousr]_[a-z0-9]{20,}|github_pat_[a-z0-9_]{20,}|Bearer [a-z0-9_.-]{20,}',value))
    if path.suffix=='.json':json.loads(value,object_pairs_hook=pairs)
    return raw

def validate_reference(directory):
    raw=text(directory/'reference-review-record.json');q=json.loads(raw,object_pairs_hook=pairs)
    require(set(q)=={'schema','status','candidate','public_evidence_sha256','review_material_manifest_sha256','initial_inventory_sha256','candidate_executables','sdk_archive','files'} and q['schema']==2 and q['status']=='independent-native-reference-and-toolchain-submitted')
    c=q['candidate'];require(set(c)=={'repository','ref','commit','tree','run_id','attempt','cargo_lock_sha256','product_version','feature_args'})
    require(c['repository']==REPO and c['ref']==CANDIDATE_REF and c['attempt']=='1' and c['product_version']=='0.2.0' and c['feature_args']=='stable-client,voice-vp8-only' and re.fullmatch(r'\d{1,20}',c['run_id']))
    for k in ('commit','tree'):hexstr(c[k],40)
    for digest in (c['cargo_lock_sha256'],q['public_evidence_sha256'],q['review_material_manifest_sha256'],q['initial_inventory_sha256']):hexstr(digest,64)
    require(set(q['candidate_executables'])=={'relayhush-desktop.exe','relayhush-server.exe'})
    for row in q['candidate_executables'].values():record(row)
    record(q['sdk_archive']);files=q['files']
    core={'native-reference-review.json','component-dispositions.json','native_toolchain_provenance.json'}
    require(core<=set(files) and 4<=len(files)<=120)
    require({path.relative_to(directory).as_posix() for path in directory.rglob('*') if path.is_file()}==set(files)|{'reference-review-record.json'})
    for name,row in files.items():
        relative(name);require(name in core or name.startswith('toolchain-notices/') and PurePosixPath(name).suffix in {'.json','.txt','.md'})
        record(row);data=text(directory/name);require(row=={'size':len(data),'sha256':hashlib.sha256(data).hexdigest()})
    toolchain=json.loads(text(directory/'native_toolchain_provenance.json'),object_pairs_hook=pairs)
    require(toolchain['schema']==1 and toolchain['status']=='independently-reviewed-toolchain-rights'
            and toolchain['candidate']=={'commit':c['commit'],'tree':c['tree'],'run_id':c['run_id'],'attempt':c['attempt'],
                                         'executables':q['candidate_executables'],'sdk_archive':q['sdk_archive']}
            and toolchain['initial_inventory_sha256']==q['initial_inventory_sha256']
            and toolchain['review_material_manifest_sha256']==q['review_material_manifest_sha256']
            and bool(toolchain['reviewer']) and bool(toolchain['review_record'])
            and isinstance(toolchain.get('duplicate_runtime_archive_members'),list))
    names=set()
    for row in toolchain['toolchain_notices']:
        name='toolchain-notices/'+relative(row['path']);require(name not in names and name in files and files[name]=={'size':row['size'],'sha256':row['sha256']});names.add(name)
    require(names and names==set(files)-core)
    delta=json.loads(text(directory/'native-reference-review.json'),object_pairs_hook=pairs)
    keys={'schema','status','reviewer','review_record','source_commit','run_id','run_attempt','initial_inventory_sha256','base_reference_sha256','removed_components','no_g722_patch_sha256','graphs','generated_notice_headings','generated_license_sha256','gn_target_source_inventory_sha256','native_notices_canonical_sha256','sdk_archive','executables'}
    require(set(delta)==keys and delta['schema']==1 and delta['status']=='independently-reviewed-native-reference-delta' and delta['removed_components']==['g722'])
    require(delta['source_commit']==c['commit'] and delta['run_id']==c['run_id'] and delta['run_attempt']==c['attempt'] and delta['initial_inventory_sha256']==q['initial_inventory_sha256'] and delta['sdk_archive']==q['sdk_archive'] and delta['executables']==q['candidate_executables'])
    for k in ('base_reference_sha256','no_g722_patch_sha256','generated_license_sha256','gn_target_source_inventory_sha256','native_notices_canonical_sha256'):hexstr(delta[k],64)
    require(set(delta['graphs'])=={'gn_webrtc_deps.stdout','gn_default_deps.stdout'} and bool(delta['reviewer']) and bool(delta['review_record']) and 'g722' not in [x.lower() for x in delta['generated_notice_headings']])
    for row in delta['graphs'].values():require(set(row)=={'sha256','targets'} and type(row['targets']) is int and row['targets']>0);hexstr(row['sha256'],64)
    print('INDEPENDENT_NATIVE_REFERENCE_RECORD_SCHEMA_VERIFIED '+hashlib.sha256(raw).hexdigest()+'; factual reference delta, no package approval')

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('--expected-sha',required=True);p.add_argument('--lane',choices=('package','reference'),default='package');args=p.parse_args();sha=args.expected_sha;hexstr(sha,40)
    ref=REFERENCE_REF if args.lane=='reference' else REF
    require(all(os.environ.get(k)==v for k,v in {'GITHUB_ACTIONS':'true','RUNNER_ENVIRONMENT':'github-hosted','GITHUB_REPOSITORY':REPO,'GITHUB_REF':ref,'GITHUB_ACTOR':OWNER,'GITHUB_RUN_ATTEMPT':'1','GITHUB_EVENT_NAME':'push','GITHUB_SHA':sha}.items()))
    event=json.loads(Path(os.environ['GITHUB_EVENT_PATH']).read_bytes(),object_pairs_hook=pairs)
    require(event['ref']==ref and event['before']=='0'*40 and event['after']==sha and event['created'] is True and event['forced'] is False and event['deleted'] is False)
    project=Path(os.environ['GITHUB_WORKSPACE']).resolve()
    require(subprocess.check_output(['git','-C',str(project),'rev-parse','HEAD'],timeout=30).decode().strip()==sha)
    if args.lane=='reference':validate_reference(project/REFERENCE_DIR);return
    directory=project/REVIEW_DIR;raw=text(directory/'review-record.json')
    q=json.loads(raw,object_pairs_hook=pairs)
    require(set(q)=={'schema','status','candidate','public_evidence_sha256','inventory_sha256','candidate_executables','package_manifest','files'} and q['schema']==1 and q['status']=='independent-review-submitted')
    c=q['candidate'];require(set(c)=={'repository','ref','commit','tree','run_id','attempt','cargo_lock_sha256','product_version','feature_args'})
    require(c['repository']==REPO and c['ref']==CANDIDATE_REF and c['attempt']=='1' and c['product_version']=='0.2.0' and c['feature_args']=='stable-client,voice-vp8-only' and re.fullmatch(r'\d{1,20}',c['run_id']))
    for k in ('commit','tree'):hexstr(c[k],40)
    for digest in (c['cargo_lock_sha256'],q['public_evidence_sha256'],q['inventory_sha256']):hexstr(digest,64)
    require(set(q['candidate_executables'])=={'relayhush-desktop.exe','relayhush-server.exe'})
    for row in q['candidate_executables'].values():record(row)
    require(2<len(q['package_manifest'])<=10000 and 'PACKAGE-MANIFEST.json' in q['package_manifest'])
    for name,row in q['package_manifest'].items():relative(name);record(row)
    files=q['files'];require(CORE<=set(files) and len(files)<=120)
    require({path.relative_to(directory).as_posix() for path in directory.rglob('*') if path.is_file()}==set(files)|{'review-record.json'})
    for name,row in files.items():
        relative(name);require(name in CORE or (name.startswith('proofs/') and PurePosixPath(name).suffix in {'.json','.txt','.md'}))
        record(row);data=text(directory/name);require(row=={'size':len(data),'sha256':hashlib.sha256(data).hexdigest()})
    print('INDEPENDENT_REVIEW_RECORD_SCHEMA_VERIFIED '+hashlib.sha256(raw).hexdigest()+'; factual data only, not automatic legal approval')

if __name__=='__main__':
    try:main()
    except (ValueError,OSError,KeyError,TypeError,subprocess.SubprocessError):raise SystemExit('REVIEW_SOURCE_SIGNER_BLOCKED')
