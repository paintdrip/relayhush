"""Private exact native COFF table -> actual GN outputs/input rules, text facts only."""
import collections
import hashlib
import os
from pathlib import Path, PurePosixPath
import re
import msvc_archive_identity as coff

MAX_MEMBERS=15000
PART=re.compile(r'[A-Za-z0-9_.+@~-]{1,180}')
HEX=re.compile(r'[a-f0-9]{64}')
BASENAME=re.compile(r'[A-Za-z0-9_.+@~-]{1,180}\.(?:obj|o)')
RULE=re.compile(r'[A-Za-z0-9_.+-]{1,120}')
REASONS={'coff-index-unverified','unsafe-qualified-name','ambiguous-qualified-name','archive-name-mismatch','gn-output-unverified','gn-rule-unverified','gn-input-unverified','archive-object-bytes-differ'}

class ProjectionError(ValueError):pass

def require(ok,label):
    if not ok:raise ProjectionError(label)

def sha_bytes(raw):return hashlib.sha256(raw).hexdigest()
def pin(path):
    require(path.is_file() and path.resolve()==path,'gn-input-unverified')
    with path.open('rb') as f:return {'size':path.stat().st_size,'sha256':hashlib.file_digest(f,'sha256').hexdigest()}
def record(raw):return {'size':len(raw),'sha256':sha_bytes(raw)}

def safe_relative(value):
    require(isinstance(value,str) and len(value)<=320,'unsafe-qualified-name')
    p=PurePosixPath(value)
    require(not p.is_absolute() and p.as_posix()==value and p.parts and all(x not in ('.','..') and PART.fullmatch(x) for x in p.parts),'unsafe-qualified-name')
    return value

def qualified_member(raw):
    name=safe_relative(raw.replace('\\','/'))
    p=PurePosixPath(name)
    require(len(p.parts)>=2 and p.parts[0]=='obj' and BASENAME.fullmatch(p.name),'unsafe-qualified-name')
    return name

def basename(raw):
    name=raw.replace('\\','/').rsplit('/',1)[-1]
    return name if BASENAME.fullmatch(name) else '<redacted>'

def logical_lines(text):
    pending=''
    for line in text.splitlines():
        if pending:line=pending+line.lstrip()
        if line.endswith('$') and not line.endswith('$$'):
            pending=line[:-1];continue
        pending='';yield line
    require(not pending,'gn-rule-unverified')

def gn_rules(out,wanted):
    rows=collections.defaultdict(list);folded={name.casefold():name for name in wanted}
    for path in out.rglob('*.ninja'):
        require(path.is_file() and path.resolve()==path,'gn-rule-unverified')
        for line in logical_lines(path.read_text(encoding='utf-8-sig')):
            if not line.startswith('build '):continue
            match=re.match(r'^build\s+([^:]+):\s+(\S+)(?:\s+(.*))?$',line)
            if not match:continue
            outputs,rule,inputs=match.groups()
            for raw in outputs.split():
                normalized=raw.replace('\\','/');name=folded.get(normalized.casefold())
                if name is None:continue
                # The exact spelling and one rule are mandatory. Outputs may
                # have explicit path-qualified duplicate basenames, never
                # multiple candidate rules for the same Windows output path.
                rows[name].append((normalized,rule,inputs or '',sha_bytes(line.encode())))
    return rows

def rule_inputs(source_root,out,row,name):
    normalized,rule,inputs,rule_hash=row
    require(normalized==name and RULE.fullmatch(rule),'gn-rule-unverified')
    # Use explicit inputs only; no source is guessed from a dependency stamp,
    # filename basename, command line or search path. Generated C/ASM inputs
    # are tracked by exact output-relative file identity, not assumed licenses.
    words=[]
    for raw in inputs.split():
        if raw in ('|','||','|@'):break
        words.append(raw)
    require(1<=len(words)<=64,'gn-input-unverified')
    result=[]
    for raw in words:
        value=raw.replace('$:',':')
        require('$' not in value and '\r' not in value and '\n' not in value,'gn-input-unverified')
        path=Path(os.path.abspath(out/value))
        require(path.is_relative_to(source_root) and path.is_file() and path.resolve()==path,'gn-input-unverified')
        rel=safe_relative(path.relative_to(source_root).as_posix())
        result.append({'path':rel,'kind':'generated-output' if path.is_relative_to(out) else 'source-checkout','file':pin(path)})
    require(len({x['path'].casefold() for x in result})==len(result),'gn-input-unverified')
    return rule,rule_hash,result

def redacted_row(index,raw,reason):
    require(reason in REASONS,'coff-index-unverified')
    return {'ordinal':index,'member':basename(raw),'raw_name_sha256':sha_bytes(raw.encode()),'redacted':True,'reason':reason}

def project(root,diagnostic=None):
    root=root.resolve();source=root/'sdk/webrtc-sys/libwebrtc/src';out=source/'out-rh-nf';listing=root/'evidence/archive_members.stdout';sdk=root/'custom-sdk/lib/webrtc.lib'
    if not listing.is_file():return {'schema':2,'rows':[],'redacted_count':0,'complete':False}
    raw_listing=listing.read_bytes();lines=raw_listing.decode('utf-8-sig').splitlines()
    require(0<len(lines)<=MAX_MEMBERS,'coff-index-unverified')
    result={'schema':2,'raw':record(raw_listing),'rows':[],'redacted_count':0,'complete':False}
    def redact_all(reason):
        result['rows']=[redacted_row(i,raw,reason) for i,raw in enumerate(lines)];result['redacted_count']=len(lines);return result
    try:
        require(source.is_dir() and source.resolve()==source and out.is_dir() and out.resolve()==out,'coff-index-unverified')
        archive_pin=pin(sdk);require(archive_pin==pin(out/'obj/webrtc.lib'),'coff-index-unverified');result['archive']=archive_pin
        archive=sdk.read_bytes();require(record(archive)==archive_pin,'coff-index-unverified')
        members,_,directory_sha=coff.archive_index(archive,lines);result['coff_second_linker_member_sha256']=directory_sha
    except (OSError,ValueError,coff.ArchiveIdentityError):return redact_all('coff-index-unverified')
    names=[]
    for raw in lines:
        try:names.append(qualified_member(raw))
        except ProjectionError:names.append(None)
    counts=collections.Counter(name.casefold() for name in names if name is not None)
    try:rules=gn_rules(out,{name for name in names if name is not None})
    except (OSError,ValueError,ProjectionError):return redact_all('gn-rule-unverified')
    for i,(raw,name,member) in enumerate(zip(lines,names,members)):
        try:
            require(name is not None,'unsafe-qualified-name');require(counts[name.casefold()]==1,'ambiguous-qualified-name')
            require(member['name'].replace('\\','/')==name,'archive-name-mismatch')
            path=out/PurePosixPath(name);require(path.is_file() and path.resolve()==path and path.is_relative_to(out),'gn-output-unverified')
            native_bytes=archive[member['start']:member['end']];object_pin=record(native_bytes)
            require(path.stat().st_size==object_pin['size'] and path.read_bytes()==native_bytes,'archive-object-bytes-differ')
            require(len(rules.get(name,[]))==1,'gn-rule-unverified')
            rule,rule_sha,inputs=rule_inputs(source,out,rules[name][0],name)
            result['rows'].append({'ordinal':i,'member':PurePosixPath(name).name,'raw_name':raw,'normalized_name':name,
                'raw_name_sha256':sha_bytes(raw.encode()),'object':object_pin,'archive_header_offset':member['offset'],
                'rule':rule,'rule_sha256':rule_sha,'origins':[x['path'] for x in inputs],'inputs':inputs,'redacted':False})
        except (OSError,ProjectionError) as exc:
            code=str(exc) if isinstance(exc,ProjectionError) else 'gn-output-unverified'
            code=code if code in REASONS else 'gn-rule-unverified'
            result['rows'].append(redacted_row(i,raw,code))
            if diagnostic:
                # Explicitly safe canonical *archive-relative* names only,
                # never a runner path or raw failed input. Diagnostic counts
                # disclose the exact GN matching phase without granting it.
                diagnostic({'ordinal':i,'member':basename(raw),'raw_name_sha256':sha_bytes(raw.encode()),'reason':code,
                    'normalized_candidate':name if name is not None and member['name'].replace('\\','/')==name else None,
                    'matching_rule_count':len(rules.get(name,[]))})
    result['redacted_count']=sum(row['redacted'] for row in result['rows']);result['complete']=not result['redacted_count'] and bool(result['rows'])
    return result

def validate(value):
    def valid_pin(p):return isinstance(p,dict) and set(p)=={'size','sha256'} and type(p['size']) is int and p['size']>=0 and isinstance(p['sha256'],str) and HEX.fullmatch(p['sha256'])
    require(isinstance(value,dict) and {'schema','rows','redacted_count','complete'}<=set(value)<= {'schema','rows','redacted_count','complete','raw','archive','coff_second_linker_member_sha256'} and value['schema']==2,'coff-index-unverified')
    rows=value['rows'];require(isinstance(rows,list) and len(rows)<=MAX_MEMBERS and type(value['complete']) is bool and type(value['redacted_count']) is int,'coff-index-unverified')
    for key in ('raw','archive'):
        if key in value:require(valid_pin(value[key]),'coff-index-unverified')
    if 'coff_second_linker_member_sha256' in value:require(HEX.fullmatch(value['coff_second_linker_member_sha256']),'coff-index-unverified')
    seen=set();redactions=0;last_offset=0
    for i,row in enumerate(rows):
        require(isinstance(row,dict) and row.get('ordinal')==i and type(row.get('redacted')) is bool and isinstance(row.get('raw_name_sha256'),str) and HEX.fullmatch(row['raw_name_sha256']),'coff-index-unverified')
        if row['redacted']:
            require(set(row)=={'ordinal','member','raw_name_sha256','redacted','reason'} and (row['member']=='<redacted>' or BASENAME.fullmatch(row['member'])) and row['reason'] in REASONS,'coff-index-unverified');redactions+=1;continue
        require(set(row)=={'ordinal','member','raw_name','normalized_name','raw_name_sha256','object','archive_header_offset','rule','rule_sha256','origins','inputs','redacted'},'coff-index-unverified')
        name=qualified_member(row['raw_name']);require(row['normalized_name']==name and row['member']==PurePosixPath(name).name and sha_bytes(row['raw_name'].encode())==row['raw_name_sha256'] and name.casefold() not in seen,'coff-index-unverified');seen.add(name.casefold())
        require(valid_pin(row['object']) and row['object']['size']>0 and type(row['archive_header_offset']) is int and row['archive_header_offset']>last_offset and RULE.fullmatch(row['rule']) and HEX.fullmatch(row['rule_sha256']),'coff-index-unverified');last_offset=row['archive_header_offset']
        require(isinstance(row['inputs'],list) and 1<=len(row['inputs'])<=64,'gn-input-unverified')
        origins=[]
        for item in row['inputs']:
            require(isinstance(item,dict) and set(item)=={'path','kind','file'} and item['kind'] in {'generated-output','source-checkout'} and valid_pin(item['file']),'gn-input-unverified');origins.append(safe_relative(item['path']))
        require(row['origins']==origins and len({x.casefold() for x in origins})==len(origins),'gn-input-unverified')
    require(value['redacted_count']==redactions and value['complete']==(bool(rows) and redactions==0),'coff-index-unverified')
    if value['complete']:require({'raw','archive','coff_second_linker_member_sha256'}<=set(value),'coff-index-unverified')
    return value
