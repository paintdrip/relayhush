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
import rust_notices

ROOT_IDS = {'msvc','windows-sdk','clang','rust-toolchain','desktop-target',
            'server-target','sdk','build','source','staged-source','cargo-home','scratch','runner-temp'}
MAX_TOOL_TEXT = 128 * 1024 * 1024
# Actual ordinary VS2022 held GPUI debug map was 146,353,693 bytes
# (52718229828). Allow complete observed map rows, never truncate/filter.
# Only the two exact map evidence entries can use this separate cap.
MAX_LINK_MAP_TEXT = 256 * 1024 * 1024
LINK_MAP_FILES = {'maps/desktop.txt','maps/server.txt'}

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


def rust_original(name):
    for filename, pin in rust_notices.ORIGINALS.items():
        if name == 'original-notices/third-party/rust-toolchain/' + filename:
            return pin


def verify_legal_text(raw, expected, *, name=None):
    require(file_record_bytes(raw)==checked_record(expected),'RIGHTS_LEGAL_SOURCE_HASH_MISMATCH')
    original=rust_original(name)
    require(original is None or expected==original,'RIGHTS_RUSTC_COPYRIGHT_IDENTITY')
    text(raw,original['size'] if original else MAX_LEGAL_TEXT)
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


def normalize_tool_text(raw, roots, *, gn_paths=False, linked_map=False):
    """Replace only known exact root prefixes, preserving every observed line."""
    require(not (gn_paths and linked_map),'RIGHTS_CONFLICTING_TEXT_SCOPE')
    value=text(raw,MAX_LINK_MAP_TEXT if linked_map else MAX_TOOL_TEXT,utf16=True)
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
    try:
        inputs=builder.read_link_input_rows(raw)
    except (builder.BuildError,UnicodeError,ValueError) as exc:
        # Fixed parser category only, no path or untrusted response text.
        label=str(exc) if isinstance(exc,builder.BuildError) and re.fullmatch(r'FINAL_LINK_INPUT_[A-Z_]+',str(exc)) else type(exc).__name__
        raise ReviewMaterialError('RIGHTS_RSP_FORMAT_REFUSED_'+label) from None
    return project_link_input_rows(inputs,roots,observe)


def project_link_input_rows(inputs,roots,observe):
    # A verbose search receipt is a separate actual observation, not an
    # invented original RSP line. Every typed source identity still hashes
    # its actual retained file under an exact known root.
    normalized=validate_roots(roots)
    require(isinstance(inputs,list) and 0<len(inputs)<=2_000_000,'RIGHTS_LINK_INPUT_ROW_LIMIT')
    require(all(isinstance(x,dict) and set(x)=={'kind','path'} and
                x['kind'] in {'file','default-library','natvis-debugger-visualizer','verbose-search-library'}
                for x in inputs),'RIGHTS_LINK_INPUT_KIND')
    rows=[]
    for index,item in enumerate(inputs,1):
        p=PureWindowsPath(item['path'])
        root=next(((name,base) for name,base in normalized.items() if p.is_relative_to(base)),None)
        require(root is not None and '..' not in p.parts,
                'RIGHTS_UNCLASSIFIED_LINK_INPUT row='+str(index)+' kind='+item['kind'])
        name,base=root
        relative=normalized_relative(p.relative_to(base))
        result=observe(p,name)
        # Independent rights review requires *every* actual input, including
        # rustc-generated temporary COFFs, to be retained and hashed. The exact
        # final rustc bin link uses -C save-temps=yes; no missing ephemeral
        # object is a reviewable substitute for its original bytes.
        require(result is not None,'RIGHTS_REQUIRED_LINK_INPUT_MISSING row='+str(index)+' root='+name+' kind='+item['kind'])
        row={'input_kind':item['kind'],'root':name,'relative_path':relative,
             'status':'retained-and-hashed','file':checked_record(result)}
        rows.append(row)
    require(len(rows)==len(inputs),'RIGHTS_RSP_ROW_COUNT')
    return rows


def bind_installed_inputs(rows, observed):
    """Every installed library matches the actual ordered RSP and search observations."""
    # Win32/MSVC returns a mix of original and canonical spelling. The
    # actual resolved plain file, known root and retained original digest
    # still must agree; casing itself is not a second Windows path identity.
    selected=observed['selected_installed_libraries']
    expected={(x['root'],x['relative_path'].casefold()):{'size':x['size'],'sha256':x['sha256']}
              for x in selected}
    require(len(expected)==len(selected),'RIGHTS_DUPLICATE_INSTALLED_LIB')
    exact_names={(x['root'],x['relative_path']) for x in selected}
    actual={};spelling_matches=0
    for row in rows:
        key=(row['root'],row['relative_path'].casefold())
        if key in expected:
            require(row['status']=='retained-and-hashed' and row['file']==expected[key],
                    'RIGHTS_INSTALLED_INPUT_HASH_MISMATCH')
            actual[key]=row['file']
            if (row['root'],row['relative_path']) not in exact_names:spelling_matches+=1
    if spelling_matches or actual!=expected or len(rows)!=observed['input_path_count']:
        # No path or untrusted identifier; show whether the actual Windows
        # spelling comparison recovered exact-byte matches or remains red.
        print('RIGHTS_INSTALLED_INPUT_PRIVATE_COUNTS '+json.dumps({
            'selected':len(expected),'matched':len(actual),'missing':len(set(expected)-set(actual)),
            'case_variant_exact_byte_rows':spelling_matches,'actual_rows':len(rows),
            'expected_rows':observed['input_path_count']},sort_keys=True),flush=True)
    require(actual==expected and len(rows)==observed['input_path_count'],'RIGHTS_INSTALLED_RSP_SET_MISMATCH')
    if 'raw_verbose' in observed:
        search=[row for row in rows if row['input_kind']=='verbose-search-library']
        require(len(search)==observed['verbose_search_count'] and
                len(rows)-len(search)==observed['rsp_input_path_count'] and
                len({(row['root'],row['relative_path'].casefold()) for row in search})==observed['verbose_search_unique_count'],
                'RIGHTS_VERBOSE_SEARCH_ROW_COUNT_MISMATCH')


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


def bundle_text_limit(name,kind):
    original=rust_original(name)
    if original:
        require(kind=='exact-original-public-legal-text','RIGHTS_RUSTC_COPYRIGHT_KIND')
        return original['size']
    if name in LINK_MAP_FILES:
        require(kind=='complete-normalized-link-map','RIGHTS_LINK_MAP_KIND_MISMATCH')
        return MAX_LINK_MAP_TEXT
    require(kind!='complete-normalized-link-map','RIGHTS_LINK_MAP_PATH_MISMATCH')
    if kind=='exact-original-public-legal-text':
        return MAX_LEGAL_TEXT
    return MAX_TOOL_TEXT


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
                relative.parts and all(PART.fullmatch(x) and not x.startswith('.') and x not in ('.','..') for x in relative.parts) and
                name not in self.files and name!='manifest.json','RIGHTS_OUTPUT_PATH')
        require(relative.suffix.lower() not in {'.exe','.dll','.lib','.a','.obj','.o','.rlib','.rmeta','.pdb','.msi','.sys','.bin','.zip','.7z','.rar','.tar','.tgz','.gz','.xz','.cso'},
                'RIGHTS_OUTPUT_BINARY_SUFFIX')
        text(raw,bundle_text_limit(name,kind))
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


def add_link_text(bundle,evidence,inventory,roots,observe=observe_local):
    """Only these actual evidence files; unrelated runner files never inspected.

    The caller must independently verify the inventory/held PE/SDK identity and
    pass the known private build/toolchain roots. No network or artifact upload.
    """
    import msvc_verbose_link as verbose
    records=inventory['evidence']
    observed=inventory['native_toolchain_observed']['link_inputs']
    for role,map_name in [('desktop','relayhush-desktop.map'),('server','server.map')]:
        role_observed=observed[role]
        pin=checked_record(records[map_name])
        raw=read_regular_text(evidence/map_name,MAX_LINK_MAP_TEXT,pin)
        map_text=text(raw,MAX_LINK_MAP_TEXT,utf16=True)
        projected=normalize_tool_text(raw,roots,linked_map=True)
        require(len(map_text.splitlines())==len(projected.decode().splitlines()),
                'RIGHTS_MAP_ROW_COUNT_CHANGED')
        bundle.add('maps/'+role+'.txt',projected,pin,'complete-normalized-link-map')
        # The original RSP and the complete actual same-link search are
        # distinctly typed. Re-derive search stdout from the exact pinned
        # Cargo trace, then verify every retained file in both observations.
        pin=checked_record(role_observed['raw_rsp'])
        rsp=read_regular_text(evidence/(role+'_link_inputs.rsp'),16*1024*1024,pin)
        raw_verbose_pin=checked_record(role_observed['raw_verbose'])
        raw_verbose=read_regular_text(evidence/(role+'_link_search.txt'),MAX_TOOL_TEXT,raw_verbose_pin)
        trace_name=role+'_artifacts.jsonl'
        trace=read_regular_text(evidence/trace_name,verbose.MAX_DIAGNOSTIC,checked_record(records[trace_name]))
        body=verbose.rust_verbose_diagnostic(trace,cargo_target='relayhush-'+role)
        require(body.encode('utf-8')==raw_verbose,'RIGHTS_ORIGINAL_LINK_SEARCH_TRACE_CHANGED')
        normalized_search=normalize_tool_text(raw_verbose,roots)
        require(len(body.splitlines())==len(normalized_search.decode().splitlines()),
                'RIGHTS_LINK_SEARCH_LINE_COUNT_CHANGED')
        search=verbose.observed_loads(body)
        require(search['libraries'] and search['unknown_search']==0 and search['unmatched_loaded']==0,
                'RIGHTS_LINK_SEARCH_STRUCTURE_INCOMPLETE')
        cache={}
        def observe_once(path,root):
            key=(path,root)
            if key not in cache:cache[key]=observe(path,root)
            return cache[key]
        rows=rsp_rows(rsp,roots,observe_once)
        search_rows=project_link_input_rows(
            [{'kind':'verbose-search-library','path':p} for p in search['libraries']],roots,observe_once)
        bind_installed_inputs(rows+search_rows,role_observed)
        bundle.add('maps/'+role+'-inputs.json',canonical(rows),pin,'complete-ordered-link-inputs')
        bundle.add('maps/'+role+'-search.txt',normalized_search,raw_verbose_pin,'complete-normalized-link-search')
        bundle.add('maps/'+role+'-search-inputs.json',canonical(search_rows),raw_verbose_pin,'complete-ordered-link-search-inputs')
        candidates=verbose.runtime_search_candidates(body,map_text,builder.read_link_input_report(rsp),require_members=True)
        bindings=role_observed['map_runtime_alias_bindings']
        require([x['alias'] for x in candidates]==[x['alias'] for x in bindings],
                'RIGHTS_RUNTIME_ARCHIVE_ALIAS_SET_CHANGED')
        for index,(item,binding) in enumerate(zip(candidates,bindings)):
            identity=project_link_input_rows([{'kind':'verbose-search-library','path':item['path']}],roots,observe_once)[0]
            inp=binding['input']
            require(item['members']==binding['members'] and identity['root']==inp['root'] and
                    identity['relative_path'].casefold()==inp['relative_path'].casefold() and
                    identity['file']=={'sha256':inp['sha256'],'size':inp['size']},
                    'RIGHTS_RUNTIME_ARCHIVE_LIBRARY_CHANGED')
            membership=binding['archive_membership']
            require(membership['index']==index,'RIGHTS_RUNTIME_ARCHIVE_INDEX_CHANGED')
            member_pin=checked_record(membership['raw_listing'])
            listing=read_regular_text(evidence/(role+'_runtime_archive_'+str(index)+'.txt'),32*1024*1024,member_pin)
            actual_receipt=verbose.exact_archive_member_receipt(listing,item['members'],item['path'],
                {'sha256':inp['sha256'],'size':inp['size']},item['alias'],map_text)
            proof=verbose.archive_member_projection(listing,item['members'],duplicate_groups=actual_receipt['duplicate_groups'])
            require(proof['receipt']['member_count']==membership['member_count'] and
                    proof['receipt']['matched_member_count']==membership['matched_member_count']==len(item['members']) and
                    proof['receipt']['duplicate_groups']==membership['duplicate_groups'],
                    'RIGHTS_RUNTIME_ARCHIVE_MEMBER_COUNT_OR_DUPLICATE_IDENTITY_CHANGED')
            bundle.add('maps/'+role+'-runtime-archive-'+str(index)+'.json',
                canonical({'alias':item['alias'],'library':inp,**proof}),member_pin,'complete-ordered-runtime-member-identities')


def add_native_source_text(bundle,evidence,sdk,inventory,roots):
    records=inventory['evidence']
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


def add_link_and_source_text(bundle,evidence,sdk,inventory,roots,observe=observe_local):
    add_link_text(bundle,evidence,inventory,roots,observe)
    add_native_source_text(bundle,evidence,sdk,inventory,roots)

def exact_legal_source(bundle, name, path, sha, size=None):
    # Only the two exact rustc originals, including the 15,119,285-byte
    # COPYRIGHT.html, use their individual bound. All text guards still apply.
    dest='original-notices/'+name
    original=rust_original(dest)
    if original:
        require({'size':size,'sha256':sha} == original, 'RIGHTS_RUSTC_COPYRIGHT_IDENTITY')
    raw=read_regular_text(path,original['size'] if original else MAX_LEGAL_TEXT)
    pin=file_record_bytes(raw)
    require(pin['sha256']==sha and (size is None or pin['size']==size),'RIGHTS_ORIGINAL_NOTICE_CHANGED')
    bundle.add(dest,verify_legal_text(raw,pin,name=dest),pin,'exact-original-public-legal-text')


def safe_source_relative(name):
    relative=PurePosixPath(name)
    require(relative.as_posix()==name and not relative.is_absolute() and
            relative.parts and all(PART.fullmatch(x) and not x.startswith('.') and x not in ('.','..') for x in relative.parts),
            'RIGHTS_NOTICE_RELATIVE_PATH')
    return relative


def add_original_notice_text(bundle, review_dir, inventory):
    """Only original texts explicitly enumerated and hashed by the collector."""
    native=inventory['native_notices']
    rust_toolchain=inventory['rust_toolchain_notices']
    require(native and rust_toolchain,'RIGHTS_ORIGINAL_NATIVE_OR_RUST_TERMS_MISSING')
    prefix='third-party/rust-toolchain/'
    expected={prefix+name:pin for name,pin in rust_notices.ORIGINALS.items()}
    expected[prefix+'rustc-version.txt']=checked_record(inventory['evidence']['rustc_version.stdout'])
    require(len(rust_toolchain)==len(expected) and
            {row['path']:checked_record({'size':row['size'],'sha256':row['sha256']})
             for row in rust_toolchain}==expected, 'RIGHTS_RUSTC_NOTICE_SET')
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
        limit=bundle_text_limit(rel,pin['kind'])
        body=read_regular_text(child,limit,pin['file'])
        if pin['kind']=='exact-original-public-legal-text':
            verify_legal_text(body,pin['original'],name=rel)
        else:
            text(body,limit)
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


def candidate_from_public(public):
    c=public['candidate']
    return {'commit':c['commit'],'tree':c['tree'],'run_id':c['run_id'],'attempt':c['attempt'],
            'executables':public['candidate_executables'],'sdk_archive':public['raw_evidence_records']['sdk/lib/webrtc.lib']}


def read_actual_candidate(root, candidate):
    for relative,name in [('cargo-target/'+builder.TARGET+'/release/relayhush-desktop.exe','relayhush-desktop.exe'),
                          ('server-cargo-target/'+builder.TARGET+'/release/relayhush-server.exe','relayhush-server.exe')]:
        require(observe_local(root/relative,'build')==candidate['executables'][name],
                'RIGHTS_HELD_EXE_CHANGED')
    require(observe_local(root/'custom-sdk/lib/webrtc.lib','sdk')==candidate['sdk_archive'],
            'RIGHTS_HELD_SDK_CHANGED')


def prepare_held_text_bundle(root, inventory_path, public, *, out=None):
    """Same-runner private projection only. The caller separately authorizes export."""
    import shader_compiler_binding as shader_source
    require(root.resolve()==root and inventory_path.resolve()==inventory_path and
            inventory_path==root.parent/(root.name+'-private-review')/'candidate-inventory.json',
            'RIGHTS_INITIAL_INVENTORY_PATH')
    actual_raw=read_regular_text(inventory_path,MAX_TOOL_TEXT)
    initial=file_record_bytes(actual_raw)
    require(initial['sha256']==public['inventory_sha256'],'RIGHTS_INITIAL_INVENTORY_SHA')
    inventory=json.loads(actual_raw)
    require('gn-json' in inventory['evidence'] and public['gn']['targets'] and public['gn']['sources'],
            'RIGHTS_COMPLETE_GN_PROOF_REQUIRED')
    candidate=candidate_from_public(public)
    require(inventory['checkout']==candidate['commit'] and inventory['executables']==candidate['executables'] and
            inventory['evidence']['sdk/lib/webrtc.lib']==candidate['sdk_archive'],'RIGHTS_INITIAL_CANDIDATE_CHANGED')
    read_actual_candidate(root,candidate)
    import native_archive_projection as archive_projection
    archive=archive_projection.validate(archive_projection.project(root))
    require(archive['complete'] and archive==public['archive'],'RIGHTS_COMPLETE_NATIVE_ARCHIVE_SOURCE_BINDING_CHANGED_OR_INCOMPLETE')
    import verify_noffmpeg as screen
    require(set(public.get('codec_bundle_proof',{}).get('source_bound_members',{}))==set(screen.exact_bundle_sources()),'RIGHTS_EXACT_SOURCE_BOUND_BUNDLE_PROOF_INCOMPLETE')
    roots_doc=root/'evidence/rights-private-roots.json'
    roots={name:Path(value) for name,value in json.loads(read_regular_text(roots_doc,64*1024)).items()}
    validate_roots(roots)
    import os
    temp=Path(os.environ['RUNNER_TEMP']).resolve()
    expected_source=Path(os.environ['GITHUB_WORKSPACE']).resolve()
    observed=inventory['native_toolchain_observed']
    require(roots['build']==root and roots['desktop-target']==root/'cargo-target' and
            roots['server-target']==root/'server-cargo-target' and roots['sdk']==root/'custom-sdk' and
            roots['source']==expected_source and roots['staged-source']==root.parent/(root.name+'-source-stage')/'prepared/source' and
            roots['clang']==root/'sdk/webrtc-sys/libwebrtc/src/third_party/llvm-build/Release+Asserts' and
            roots['windows-sdk']==(Path(os.environ['ProgramFiles(x86)'])/'Windows Kits/10/Lib').resolve() and
            roots['msvc'].name==observed['msvc_linker']['version'] and
            roots['scratch']==Path(os.environ.get('TEMP',str(temp))).resolve() and
            roots.get('runner-temp',temp)==temp and
            roots['cargo-home']==Path(os.environ.get('CARGO_HOME',str(Path.home()/'.cargo'))).resolve() and
            all(path.resolve()==path and path.is_dir() for path in roots.values()),'RIGHTS_PRIVATE_ROOT_BINDING')
    dest=root/'rights-review-material' if out is None else out
    require(dest.parent==root and dest.name in {'rights-review-material','rights-review-material-recheck'},'RIGHTS_OUTPUT_SCOPE')
    import msvc_license_identity as legal
    vswhere=Path(os.environ['ProgramFiles(x86)'])/'Microsoft Visual Studio/Installer/vswhere.exe'
    installation=legal.observe(vswhere,roots['msvc'].parents[3],roots['msvc'],builder.clean_env(os.environ))
    require(installation==observed['msvc_installation']==public['toolchain']['msvc_installation'],'RIGHTS_INSTALLED_LICENSE_IDENTITY_CHANGED')
    bundle=PrivateTextBundle(dest)
    legal_identity=canonical(installation)
    bundle.add('toolchain/msvc-installation.json',legal_identity,file_record_bytes(legal_identity),'installed-vs-identity-and-redist-observation')
    evidence=root/'evidence'
    add_link_and_source_text(bundle,evidence,root/'custom-sdk',inventory,roots)
    add_gn_source_index(bundle,inventory_path.parent,inventory,roots)
    add_original_notice_text(bundle,inventory_path.parent,inventory)
    add_renderer_source_text(bundle,evidence,inventory,roots,candidate)
    read_actual_candidate(root,candidate)
    bundle.finish(candidate,initial)
    return verify_bundle(dest,candidate,initial)


def add_renderer_source_text(bundle,evidence,inventory,roots,candidate):
    import shader_compiler_binding as shader_source
    binding=evidence/'gpui-shader-compiler-binding.json'
    raw=read_regular_text(binding,MAX_TOOL_TEXT,inventory['evidence']['gpui-shader-compiler-binding.json'])
    receipt=json.loads(raw)
    require(receipt['status']=='exact-16-renderer-objects-reproduced-not-rights-approval' and
            receipt['executable']==candidate['executables']['relayhush-desktop.exe'] and
            receipt['profile']=='release','RIGHTS_SHADER_COMPILER_RECEIPT')
    bundle.add('renderer/compiler-binding.json',raw,file_record_bytes(raw),'exact-source-and-compiler-byte-relationship')
    identity='gpui_renderer_d3d11-0.3.0'
    source_archive=shader_source.archive(roots['cargo-home'],identity)
    require(receipt['renderer_archive_sha256']==shader_source.PINS[identity],'RIGHTS_RENDERER_ARCHIVE_BINDING')
    for name,pin in receipt['source_files'].items():
        require(name in {'build.rs','src/shaders.hlsl'},'RIGHTS_RENDERER_SOURCE_SET')
        path,actual_pin=shader_source.source_file(roots['cargo-home'],identity,name,source_archive)
        require(actual_pin==pin,'RIGHTS_RENDERER_SOURCE_HASH')
        raw=read_regular_text(path,MAX_LEGAL_TEXT,pin)
        bundle.add('renderer/original/'+name,raw,pin,'exact-public-renderer-source-text')
    require(set(receipt['source_files'])=={'build.rs','src/shaders.hlsl'},'RIGHTS_RENDERER_SOURCE_SET')


def observed_tool_identities(observed, shader):
    require(shader['status']=='exact-16-renderer-objects-reproduced-not-rights-approval' and shader['profile']=='release',
            'RIGHTS_SHADER_COMPILER_ACTUAL_RELEASE_REQUIRED')
    return {
        'msvc':{**observed['msvc_linker'],'dumpbin_sha256':observed['msvc_dumpbin_sha256'],'installation':observed['msvc_installation']},
        'windows_sdk':{'libraries':{role:[row for row in value['selected_installed_libraries'] if row['root']=='windows-sdk']
                                    for role,value in observed['link_inputs'].items()},'shader_compiler':shader['compiler']},
        'clang':{'sha256':observed['clang_sha256']},
        'ninja':{'sha256':observed['ninja_sha256']},
        'gn':{'sha256':observed['gn_sha256']},
        'rustc':{'commit':observed['rustc_commit']}
    }


def bind_duplicate_runtime_members(observed,reviewed):
    """Explicit independent rights scope over every real same-archive candidate.

    A duplicate basename is not a second archive/library origin, but distinct
    object bytes are never silently identified as one or declared licensed.
    The independent reviewer must explicitly cover ALL observed candidates.
    """
    require(isinstance(reviewed,list),'RIGHTS_DUPLICATE_RUNTIME_REVIEW_SCHEMA')
    expected={}
    for role,record in observed.items():
        for binding in record['map_runtime_alias_bindings']:
            inp=binding['input']
            for group in binding.get('archive_membership',{}).get('duplicate_groups',[]):
                key=(role,binding['alias'],group['map_member'])
                require(key not in expected,'RIGHTS_DUPLICATE_RUNTIME_GROUP_REPEATED')
                expected[key]=({'role':role,'library_alias':binding['alias'],'member':group['map_member'],
                    'selected_library_identity':inp['root']+'/'+inp['relative_path'],
                    'library_sha256':inp['sha256'],'library_size':inp['size'],
                    'duplicate_group_sha256':hashlib.sha256(canonical(group)).hexdigest(),
                    'candidate_objects':[{'archive_index':row['archive_index'],**row['object']} for row in group['candidates']],
                    'scope':'all-exact-archive-candidates-reviewed-under-applicable-terms'},inp['root'])
    seen=set()
    for row in reviewed:
        require(isinstance(row,dict),'RIGHTS_DUPLICATE_RUNTIME_REVIEW_ROW')
        key=(row.get('role'),row.get('library_alias'),row.get('member'))
        require(key in expected and key not in seen,'RIGHTS_DUPLICATE_RUNTIME_REVIEW_SET')
        factual,root=expected[key]
        require(set(row)==set(factual)|{'official_terms_source'} and
                {name:row[name] for name in factual}==factual,'RIGHTS_DUPLICATE_RUNTIME_CANDIDATE_SCOPE_CHANGED')
        valid_terms_source(row['official_terms_source'],root)
        seen.add(key)
    require(seen==set(expected),'RIGHTS_DUPLICATE_RUNTIME_CANDIDATE_COVERAGE_INCOMPLETE')


def bind_toolchain_review(review, public, manifest_pin, observed, shader):
    """Call only after a separately attested source record is authenticated."""
    fields={'schema','status','candidate','initial_inventory_sha256','review_material_manifest_sha256',
            'reviewer','review_record','msvc','windows_sdk','clang','ninja','gn','rustc',
            'static_runtime_objects','duplicate_runtime_archive_members','toolchain_notices','terms_assessment'}
    require(isinstance(review,dict) and set(review)==fields and review['schema']==1 and
            review['status']=='independently-reviewed-toolchain-rights' and
            review['candidate']==candidate_from_public(public) and
            review['initial_inventory_sha256']==public['inventory_sha256'] and
            review['review_material_manifest_sha256']==checked_record(manifest_pin)['sha256'] and
            isinstance(review['reviewer'],str) and bool(review['reviewer']) and
            isinstance(review['review_record'],str) and bool(review['review_record']),
            'RIGHTS_SEPARATE_TOOLCHAIN_REVIEW_IDENTITY')
    for key,value in observed_tool_identities(observed,shader).items():
        require(review[key]==value,'RIGHTS_REVIEWED_TOOLCHAIN_IDENTITY_CHANGED')
    bind_runtime_members(observed['link_inputs'],review['static_runtime_objects'])
    bind_duplicate_runtime_members(observed['link_inputs'],review['duplicate_runtime_archive_members'])
    expected={'msvc':'msvc','windows_sdk':'windows-sdk','clang_runtime':'clang','rust_runtime':'rust-toolchain','gpui_shader_output':'windows-sdk'}
    assessment=review['terms_assessment']
    require(set(assessment)==set(expected),'RIGHTS_INCOMPLETE_TERMS_ASSESSMENT')
    for name,row in assessment.items():
        require(set(row)=={'official_sources','decision'} and isinstance(row['official_sources'],list) and
                0<len(row['official_sources'])<=10 and isinstance(row['decision'],str) and
                0<len(row['decision'])<=4000 and not SENSITIVE.search(row['decision']),
                'RIGHTS_TERMS_ASSESSMENT_SCHEMA')
        for url in row['official_sources']:valid_terms_source(url,expected[name])
    notices=review['toolchain_notices']
    require(isinstance(notices,list) and 0<len(notices)<=100,'RIGHTS_ACTUAL_TOOLCHAIN_NOTICE_DECISION_MISSING')
    names=set()
    for row in notices:
        require(set(row)=={'path','source','sha256','size','include','reason','root'} and
                type(row['include']) is bool and isinstance(row['reason'],str) and 0<len(row['reason'])<=4000 and
                not SENSITIVE.search(row['reason']),'RIGHTS_TOOLCHAIN_NOTICE_DECISION_SCHEMA')
        rel=safe_source_relative(row['path'])
        require(rel.suffix in {'.txt','.md','.json'} and row['path'] not in names,'RIGHTS_TOOLCHAIN_NOTICE_PATH')
        checked_record({'sha256':row['sha256'],'size':row['size']})
        valid_terms_source(row['source'],row['root']);names.add(row['path'])
    return names


def install_authenticated_toolchain_review(root, private_review, public, manifest_pin, inventory_path):
    """Copy only attested exact text and verify its relationship to live bytes.

    Authentication of private_review is the existing keyless reference
    rendezvous responsibility. This module has no network or signer path.
    """
    actual_raw=read_regular_text(inventory_path,MAX_TOOL_TEXT)
    require(file_record_bytes(actual_raw)['sha256']==public['inventory_sha256'],'RIGHTS_PRIOR_INVENTORY_CHANGED')
    inventory=json.loads(actual_raw)
    observed=inventory['native_toolchain_observed']
    shader=json.loads(read_regular_text(root/'evidence/gpui-shader-compiler-binding.json',MAX_TOOL_TEXT,
                                       inventory['evidence']['gpui-shader-compiler-binding.json']))
    raw=read_regular_text(private_review/'native_toolchain_provenance.json',MAX_LEGAL_TEXT)
    review=json.loads(raw)
    names=bind_toolchain_review(review,public,manifest_pin,observed,shader)
    actual_files={p.relative_to(private_review/'toolchain-notices').as_posix()
                  for p in (private_review/'toolchain-notices').rglob('*') if p.is_file()}
    require(names==actual_files,'RIGHTS_ATTESTED_TOOLCHAIN_FILE_SET')
    read_actual_candidate(root,candidate_from_public(public))
    staging=root/'evidence/toolchain-notices'
    result=root/'evidence/native_toolchain_provenance.json'
    require(not staging.exists() and not result.exists(),'RIGHTS_TOOLCHAIN_RECORD_ALREADY_PRESENT')
    # Validate all originals before creating any collector-consumed input.
    material={}
    for row in review['toolchain_notices']:
        name=row['path'];relative=safe_source_relative(name);pin={'sha256':row['sha256'],'size':row['size']}
        material[name]=verify_legal_text(read_regular_text(private_review/'toolchain-notices'/relative,MAX_LEGAL_TEXT,pin),pin)
    staging.mkdir()
    for name,data in material.items():
        path=staging/safe_source_relative(name);path.parent.mkdir(parents=True,exist_ok=True)
        with path.open('xb') as f:f.write(data)
    with result.open('xb') as f:f.write(raw)
    read_actual_candidate(root,candidate_from_public(public))
    return file_record_bytes(raw)
