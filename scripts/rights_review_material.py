"""Private source/text rights review projection. No upload or approval entry point.

The old numeric/hash-only frozen job must never be rerun or extended. A future
separately authorized workflow can invoke this module on its own actual held
evidence. The returned bundle contains facts, not a rights clearance.
"""
import hashlib
import json
from pathlib import Path, PureWindowsPath, PurePosixPath
import re
import stat
from urllib.parse import urlsplit

import build_noffmpeg_windows as builder

ROOT_IDS = {'msvc','windows-sdk','clang','rust-toolchain','desktop-target',
            'server-target','sdk','build','source','staged-source','cargo-home','scratch'}
MAX_TOOL_TEXT = 128 * 1024 * 1024
MAX_LEGAL_TEXT = 4 * 1024 * 1024
MAX_TOTAL_TEXT = 512 * 1024 * 1024
HEX = re.compile(r'[a-f0-9]{64}')
PART = re.compile(r'[A-Za-z0-9_.+@() -]{1,240}')
SENSITIVE = re.compile(r'(?i)-----BEGIN [A-Z ]*PRIVATE KEY|gh[pousr]_[a-z0-9]{20,}|github_pat_[a-z0-9_]{20,}|Bearer [a-z0-9_.-]{20,}|https?://[^\s"]+\?[^\s"]*=(?:[a-z0-9_%-]{16,})')
ABSOLUTE = re.compile(r'(?i)(?:[a-z]:[\\/]|\\\\[^\\\s]|//[A-Za-z0-9_.-]+/[^/\s]+/)')
MAGICS = (b'PK\x03\x04',b'PK\x05\x06',b'\x7fELF',b'!<arch>\n',b'!<thin>\n',
          b'\x1f\x8b\x08',b'\xfd7zXZ\x00',b'7z\xbc\xaf\x27\x1c',b'Rar!\x1a\x07')


class ReviewMaterialError(ValueError):
    pass


def require(condition, label):
    if not condition:
        raise ReviewMaterialError(label)


def file_record_bytes(raw):
    return {'size':len(raw), 'sha256':hashlib.sha256(raw).hexdigest()}


def checked_record(value):
    require(isinstance(value,dict) and set(value)=={'size','sha256'}
            and type(value['size']) is int and value['size']>0
            and isinstance(value['sha256'],str) and HEX.fullmatch(value['sha256']),
            'RIGHTS_RECORD_SCHEMA')
    return value


def text(raw, limit, *, utf16=False):
    require(isinstance(raw,bytes) and 0<len(raw)<=limit
            and not raw.startswith(b'MZ') and not any(m in raw for m in MAGICS),
            'RIGHTS_TEXT_SIZE_OR_FORMAT')
    try:
        value=raw.decode('utf-16') if utf16 and raw.startswith((b'\xff\xfe',b'\xfe\xff')) else raw.decode('utf-8-sig')
    except UnicodeError:
        raise ReviewMaterialError('RIGHTS_NON_TEXT') from None
    require(all(ord(c)>=32 or c in '\r\n\t\f' for c in value) and
            not SENSITIVE.search(value), 'RIGHTS_NON_TEXT_OR_SENSITIVE')
    return value


def verify_legal_text(raw, expected):
    require(file_record_bytes(raw)==checked_record(expected),'RIGHTS_LEGAL_SOURCE_HASH_MISMATCH')
    text(raw,MAX_LEGAL_TEXT)
    return raw


def validate_roots(roots):
    require(isinstance(roots,dict) and roots and set(roots)<=ROOT_IDS,'RIGHTS_UNKNOWN_ROOT_ID')
    normalized={}
    for name,value in roots.items():
        p=PureWindowsPath(value)
        require(p.is_absolute() and re.fullmatch(r'[A-Za-z]:',p.drive) and
                len(p.parts)>1 and '..' not in p.parts and not SENSITIVE.search(str(p)),
                'RIGHTS_INVALID_PRIVATE_ROOT')
        require(p not in normalized.values(),'RIGHTS_DUPLICATE_PRIVATE_ROOT')
        normalized[name]=p
    return dict(sorted(normalized.items(),key=lambda row:len(str(row[1])),reverse=True))


def normalize_tool_text(raw, roots, *, gn_paths=False):
    """Replace only known exact root prefixes, preserving every observed line."""
    value=text(raw,MAX_TOOL_TEXT,utf16=True)
    for name,root in validate_roots(roots).items():
        for variant in (str(root),root.as_posix()):
            value=re.sub(re.escape(variant)+r'[\\/]',lambda _:'@'+name+'/',value,flags=re.IGNORECASE)
    # GN source-root //foo is intentional syntax, not a host UNC path.
    if gn_paths:
        refused=re.search(r'(?i)(?:[a-z]:[\\/]|\\\\[^\\\s])',value)
    else:
        refused=ABSOLUTE.search(value)
    require(not refused and not SENSITIVE.search(value),'RIGHTS_UNCLASSIFIED_ABSOLUTE_OR_SENSITIVE_PATH')
    result=value.encode('utf-8')
    require(len(value.splitlines())==len(result.decode('utf-8').splitlines()),'RIGHTS_LINE_COUNT_CHANGED')
    return result


def normalized_relative(p):
    require(not p.is_absolute() and p.parts and all(
        part not in ('.','..') and PART.fullmatch(part) and
        not part.endswith(('.', ' ')) and not SENSITIVE.search(part) for part in p.parts),
        'RIGHTS_UNSAFE_RELATIVE_INPUT')
    return p.as_posix()


def rsp_rows(raw, roots, observe):
    """All inputs, in order. Never output a raw path or the input bytes."""
    normalized=validate_roots(roots)
    try:
        paths=builder.read_link_input_report(raw)
    except (builder.BuildError,UnicodeError,ValueError):
        raise ReviewMaterialError('RIGHTS_RSP_FORMAT_REFUSED') from None
    rows=[]
    for path in paths:
        p=PureWindowsPath(path)
        root=next(((name,base) for name,base in normalized.items() if p.is_relative_to(base)),None)
        require(root is not None and '..' not in p.parts,'RIGHTS_UNCLASSIFIED_LINK_INPUT')
        name,base=root
        relative=normalized_relative(p.relative_to(base))
        result=observe(p,name)
        if result is None:
            # Only rustc transient output may disappear after linking; a library
            # or retained build/source input that disappears is not reviewable.
            require(name=='scratch' and p.suffix.lower() in {'.obj','.o','.res'},'RIGHTS_REQUIRED_LINK_INPUT_MISSING')
            row={'root':name,'relative_path':relative,'status':'ephemeral-input-not-retained','file':None}
        else:
            row={'root':name,'relative_path':relative,'status':'retained-and-hashed','file':checked_record(result)}
        rows.append(row)
    require(len(rows)==len(paths),'RIGHTS_RSP_ROW_COUNT')
    return rows


def bind_installed_inputs(rows, observed):
    """Each independently observed installed library occurs in full RSP."""
    expected={(x['root'],x['relative_path']):{'size':x['size'],'sha256':x['sha256']}
              for x in observed['selected_installed_libraries']}
    require(len(expected)==len(observed['selected_installed_libraries']),'RIGHTS_DUPLICATE_INSTALLED_LIB')
    actual={}
    for row in rows:
        key=(row['root'],row['relative_path'])
        if key in expected:
            require(row['status']=='retained-and-hashed' and row['file']==expected[key],
                    'RIGHTS_INSTALLED_INPUT_HASH_MISMATCH')
            actual[key]=row['file']
    require(actual==expected and len(rows)==observed['input_path_count'],'RIGHTS_INSTALLED_RSP_SET_MISMATCH')


def valid_terms_source(url, root):
    require(isinstance(url,str) and not SENSITIVE.search(url),'RIGHTS_TERMS_SOURCE')
    p=urlsplit(url)
    require(p.scheme=='https' and p.hostname and not p.username and not p.password
            and not p.query and not p.fragment,'RIGHTS_TERMS_SOURCE')
    if root in ('msvc','windows-sdk'):
        require(p.hostname in {'learn.microsoft.com','visualstudio.microsoft.com','www.microsoft.com','microsoft.com'},
                'RIGHTS_MSVC_TERMS_NOT_OFFICIAL')
    elif root=='clang':
        require((p.hostname in {'llvm.org','www.llvm.org','releases.llvm.org'} or
                 p.hostname in {'github.com','raw.githubusercontent.com'} and p.path.startswith('/llvm/llvm-project/')),
                'RIGHTS_LLVM_TERMS_NOT_OFFICIAL')
    elif root=='rust-toolchain':
        require((p.hostname in {'rust-lang.org','www.rust-lang.org','doc.rust-lang.org'} or
                 p.hostname in {'github.com','raw.githubusercontent.com'} and p.path.startswith('/rust-lang/')),
                'RIGHTS_RUST_TERMS_NOT_OFFICIAL')
    else:
        raise ReviewMaterialError('RIGHTS_RUNTIME_ROOT_UNKNOWN')


def bind_runtime_members(observed, reviewed):
    """Check a separately attested review against exact *observations*.

    This does not decide whether the official terms grant distribution.
    """
    require(set(observed)==set(reviewed)=={'desktop','server'},'RIGHTS_RUNTIME_ROLES')
    for role in sorted(observed):
        expected={}
        for binding in observed[role]['map_runtime_alias_bindings']:
            inp=binding['input']
            require(inp['name'].lower().removesuffix('.lib')==binding['alias'].lower().removesuffix('.lib'),
                    'RIGHTS_RUNTIME_ALIAS_DIFFERS')
            for member in binding['members']:
                key=(binding['alias'].lower().removesuffix('.lib'),member)
                require(key not in expected,'RIGHTS_RUNTIME_DUPLICATE_OBSERVED')
                expected[key]=inp
        seen=set()
        for row in reviewed[role]:
            key=(row['library_alias'].lower().removesuffix('.lib'),row['member'])
            require(key in expected and key not in seen,'RIGHTS_UNOBSERVED_OR_DUPLICATE_REVIEWED_RUNTIME_MEMBER')
            inp=expected[key]
            require(row['selected_library_identity']==inp['root']+'/'+inp['relative_path'] and
                    row['library_sha256']==inp['sha256'] and row['library_size']==inp['size'],
                    'RIGHTS_REVIEWED_RUNTIME_LIBRARY_CHANGED')
            valid_terms_source(row['official_terms_source'],inp['root'])
            seen.add(key)
        require(seen==set(expected),'RIGHTS_MISSING_REVIEWED_RUNTIME_MEMBER')


def canonical(value):
    return (json.dumps(value,ensure_ascii=True,sort_keys=True,separators=(',',':'))+'\n').encode('ascii')


def observe_local(p, root):
    path=Path(p)
    if not path.exists():
        return None
    require(path.is_file() and path.resolve()==path and not path.is_symlink() and
            stat.S_ISREG(path.stat().st_mode),'RIGHTS_LINK_INPUT_REDIRECTED')
    with path.open('rb') as f:
        return {'size':path.stat().st_size,'sha256':hashlib.file_digest(f,'sha256').hexdigest()}


def read_regular_text(path, limit, pin=None):
    require(path.is_file() and path.resolve()==path and not path.is_symlink() and
            stat.S_ISREG(path.stat().st_mode) and 0<path.stat().st_size<=limit,
            'RIGHTS_PRIVATE_INPUT_REFUSED')
    raw=path.read_bytes()
    if pin is not None:
        require(file_record_bytes(raw)==checked_record(pin),'RIGHTS_PRIVATE_INPUT_CHANGED')
    return raw


class PrivateTextBundle:
    """Fixed fresh local directory, verified text only, manifest written last."""
    def __init__(self, path):
        self.path=path
        require(not path.exists() and path.parent.resolve()==path.parent,'RIGHTS_OUTPUT_NOT_FRESH')
        path.mkdir()
        self.files={}
        self.total=0

    def add(self, name, raw, original, kind):
        relative=PurePosixPath(name)
        require(relative.as_posix()==name and not relative.is_absolute() and
                relative.parts and all(PART.fullmatch(x) and x not in ('.','..') for x in relative.parts) and
                name not in self.files and name!='manifest.json','RIGHTS_OUTPUT_PATH')
        require(relative.suffix.lower() not in {'.exe','.dll','.lib','.a','.obj','.o','.rlib','.rmeta','.pdb','.msi','.sys','.bin','.zip','.7z','.rar','.tar','.tgz','.gz','.xz','.cso'},
                'RIGHTS_OUTPUT_BINARY_SUFFIX')
        text(raw,MAX_TOOL_TEXT)
        self.total+=len(raw)
        require(self.total<=MAX_TOTAL_TEXT,'RIGHTS_OUTPUT_TOTAL_LIMIT')
        dest=self.path/relative
        dest.parent.mkdir(parents=True,exist_ok=True)
        require(dest.parent.resolve()==dest.parent,'RIGHTS_OUTPUT_REDIRECTED')
        with dest.open('xb') as f:f.write(raw)
        self.files[name]={'file':file_record_bytes(raw),'original':checked_record(original),'kind':kind}

    def finish(self, candidate, inventory_record):
        require(set(candidate)=={'commit','tree','run_id','attempt','executables','sdk_archive'} and
                set(candidate['executables'])=={'relayhush-desktop.exe','relayhush-server.exe'},'RIGHTS_CANDIDATE_SCHEMA')
        require(all(re.fullmatch(r'[a-f0-9]{40}',candidate[x]) for x in ('commit','tree')) and
                re.fullmatch(r'[0-9]{1,20}',str(candidate['run_id'])) and str(candidate['attempt'])=='1','RIGHTS_CANDIDATE_SCOPE')
        for pin in [*candidate['executables'].values(),candidate['sdk_archive']]:checked_record(pin)
        value={'schema':1,'status':'private-source-text-evidence-not-rights-approval',
               'candidate':candidate,'initial_inventory':checked_record(inventory_record),
               'files':self.files,'bytes':self.total}
        raw=canonical(value)
        with (self.path/'manifest.json').open('xb') as f:f.write(raw)
        return value


def add_link_and_source_text(bundle, evidence, sdk, inventory, roots, observe=observe_local):
    """Only these actual evidence files; unrelated runner files never inspected.

    The caller must independently verify the inventory/held PE/SDK identity and
    pass the known private build/toolchain roots. No network or artifact upload.
    """
    records=inventory['evidence']
    observed=inventory['native_toolchain_observed']['link_inputs']
    for role,map_name in [('desktop','relayhush-desktop.map'),('server','server.map')]:
        pin=checked_record(records[map_name])
        raw=read_regular_text(evidence/map_name,MAX_TOOL_TEXT,pin)
        projected=normalize_tool_text(raw,roots)
        # Compare actual source and normalized line count, not a filtered map.
        require(len(text(raw,MAX_TOOL_TEXT,utf16=True).splitlines())==len(projected.decode().splitlines()),
                'RIGHTS_MAP_ROW_COUNT_CHANGED')
        bundle.add('maps/'+role+'.txt',projected,pin,'complete-normalized-link-map')
        pin=checked_record(observed[role]['raw_rsp'])
        rsp=read_regular_text(evidence/(role+'_link_inputs.rsp'),16*1024*1024,pin)
        rows=rsp_rows(rsp,roots,observe)
        bind_installed_inputs(rows,observed[role])
        bundle.add('maps/'+role+'-inputs.json',canonical(rows),pin,'complete-ordered-link-inputs')
    for name in ('args.gn','webrtc.ninja','desktop_capture.ninja'):
        pin=checked_record(records['sdk/'+name])
        raw=read_regular_text(sdk/name,MAX_TOOL_TEXT,pin)
        bundle.add('gn/'+name+'.txt',normalize_tool_text(raw,roots,gn_paths=True),pin,'complete-normalized-gn-ninja-input')
    for name in ('archive_members.stdout','archive_symbols.stdout','archive_demangled_symbols.stdout','archive_undefined_symbols.stdout','gn_webrtc_deps.stdout','gn_default_deps.stdout',
                 'pe_dependents.stdout','pe_imports.stdout','server_dependents.stdout','server_imports.stdout',
                 'gpui-linked-shaders.json'):
        pin=checked_record(records[name])
        raw=read_regular_text(evidence/name,MAX_TOOL_TEXT,pin)
        bundle.add('observed/'+name+'.txt',normalize_tool_text(raw,roots,gn_paths=name.startswith('gn_')),pin,'complete-normalized-observation')


def exact_legal_source(bundle, name, path, sha, size=None):
    raw=read_regular_text(path,MAX_LEGAL_TEXT)
    pin=file_record_bytes(raw)
    require(pin['sha256']==sha and (size is None or pin['size']==size),'RIGHTS_ORIGINAL_NOTICE_CHANGED')
    bundle.add('original-notices/'+name,verify_legal_text(raw,pin),pin,'exact-original-public-legal-text')


def safe_source_relative(name):
    relative=PurePosixPath(name)
    require(relative.as_posix()==name and not relative.is_absolute() and
            relative.parts and all(PART.fullmatch(x) and x not in ('.','..') for x in relative.parts),
            'RIGHTS_NOTICE_RELATIVE_PATH')
    return relative


def add_original_notice_text(bundle, review_dir, inventory):
    """Only original texts explicitly enumerated and hashed by the collector."""
    native=inventory['native_notices']
    rust_toolchain=inventory['rust_toolchain_notices']
    require(native and rust_toolchain,'RIGHTS_ORIGINAL_NATIVE_OR_RUST_TERMS_MISSING')
    for row in native+rust_toolchain+inventory.get('native_toolchain_notices',[]):
        name=row['path'];relative=safe_source_relative(name)
        require(relative.parts[:2] in {('third-party','native'),('third-party','rust-toolchain')},
                'RIGHTS_UNEXPECTED_NATIVE_NOTICE_ROOT')
        exact_legal_source(bundle,name,review_dir/'notice-material'/relative,row['sha256'],row['size'])
    graph=inventory['rust_inventory']
    require(graph['packages'] and len(graph.get('patched_packages',[]))==3,'RIGHTS_RUST_ORIGINAL_INVENTORY_INCOMPLETE')
    for crate in graph['packages']+graph['patched_packages']:
        component=crate['name']+'-'+crate['version']
        require(PART.fullmatch(component),'RIGHTS_RUST_PACKAGE_IDENTITY')
        notices={}
        for field in ('archive_notices','embedded_notices'):
            for path,digest in crate[field].items():
                require(path not in notices or notices[path]==digest,'RIGHTS_RUST_NOTICE_IDENTITY_CONFLICT')
                notices[path]=digest
        for row in crate['inherited_notices']:
            path='upstream/'+row['revision']+'/'+row['upstream_path']
            require(path not in notices,'RIGHTS_RUST_NOTICE_IDENTITY_CONFLICT')
            notices[path]=row['sha256']
        for name,digest in notices.items():
            relative=safe_source_relative(name)
            exact_legal_source(bundle,'third-party/rust/'+component+'/'+name,
                               review_dir/'rust-diagnostic/rust'/component/relative,digest)


def verify_bundle(path, expected_candidate, expected_inventory):
    """Revalidate every output byte before any separately approved export."""
    raw=read_regular_text(path/'manifest.json',16*1024*1024)
    try:
        value=json.loads(raw)
    except (ValueError,TypeError):
        raise ReviewMaterialError('RIGHTS_MANIFEST_JSON') from None
    require(raw==canonical(value) and set(value)=={'schema','status','candidate','initial_inventory','files','bytes'}
            and value['schema']==1 and value['status']=='private-source-text-evidence-not-rights-approval'
            and value['candidate']==expected_candidate and value['initial_inventory']==expected_inventory,
            'RIGHTS_BUNDLE_IDENTITY')
    files=value['files'];seen=set();total=0
    require(isinstance(files,dict) and len(files)<=20000,'RIGHTS_BUNDLE_FILE_COUNT')
    for child in path.rglob('*'):
        require(child.resolve()==child and not child.is_symlink(),'RIGHTS_BUNDLE_REDIRECTED')
        if child.is_dir():continue
        rel=child.relative_to(path).as_posix()
        if rel=='manifest.json':continue
        require(rel in files and rel not in seen,'RIGHTS_BUNDLE_UNEXPECTED_FILE')
        pin=files[rel]
        require(set(pin)=={'file','original','kind'},'RIGHTS_BUNDLE_ROW_SCHEMA')
        checked_record(pin['original'])
        body=read_regular_text(child,MAX_TOOL_TEXT,pin['file'])
        text(body,MAX_TOOL_TEXT)
        if pin['kind']=='exact-original-public-legal-text':verify_legal_text(body,pin['original'])
        total+=len(body);seen.add(rel)
    require(seen==set(files) and total==value['bytes'] and total<=MAX_TOTAL_TEXT,
            'RIGHTS_BUNDLE_SET_OR_SIZE_DIFFERS')
    return file_record_bytes(raw)

def add_gn_source_index(bundle, review_dir, inventory, roots):
    path=review_dir/'gn-target-source-inventory.json'
    raw=read_regular_text(path,MAX_TOOL_TEXT)
    pin=file_record_bytes(raw)
    require(pin['sha256']==inventory['gn_target_source_inventory_sha256'],'RIGHTS_GN_FULL_SOURCE_INDEX_CHANGED')
    bundle.add('gn/full-target-source-index.json',normalize_tool_text(raw,roots,gn_paths=True),pin,'complete-normalized-gn-target-source-index')
