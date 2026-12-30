"""Private actual MSVC /VERBOSE:LIB observation from pinned rustc diagnostics.

No upload, arbitrary library discovery, or independent approval. The linker
report body and all path/member rows remain private unless a separately
validated normalized source/text projection is prepared.
"""
import hashlib
import json
from pathlib import Path, PureWindowsPath
import re

import build_noffmpeg_windows as builder


class VerboseLinkError(ValueError):
    pass


def require(condition,label):
    if not condition:
        raise VerboseLinkError(label)


MAX_DIAGNOSTIC=128*1024*1024
MAX_VERBOSE_LINES=2_000_000


def rust_verbose_diagnostic(raw, *, cargo_target=None):
    """Only one actual final Rust link stdout diagnostic; no rendered log."""
    require(isinstance(raw,bytes) and 0<len(raw)<=MAX_DIAGNOSTIC,'VERBOSE_RUST_DIAGNOSTIC_SIZE')
    try:
        lines=raw.decode('utf-8-sig',errors='strict').splitlines()
    except UnicodeError:
        raise VerboseLinkError('VERBOSE_RUST_DIAGNOSTIC_ENCODING') from None
    messages=[]
    try:
        for line in lines:
            item=json.loads(line)
            if not isinstance(item,dict):continue
            if cargo_target is not None:
                if item.get('reason')!='compiler-message' or item.get('target',{}).get('name')!=cargo_target or item.get('target',{}).get('kind')!=['bin']:
                    continue
                item=item.get('message',{})
            elif item.get('$message_type')!='diagnostic':
                continue
            if not isinstance(item,dict) or item.get('level')!='warning' or not isinstance(item.get('code'),dict):
                continue
            code=item['code'].get('code')
            message=item.get('message')
            if not isinstance(message,str):continue
            if code=='linker_messages' and message.startswith('linker stdout: '):
                messages.append(message[len('linker stdout: '):])
            elif code=='linker_info' and 'Searching libraries' in message:
                messages.append(message)
    except (ValueError,TypeError):
        raise VerboseLinkError('VERBOSE_RUST_DIAGNOSTIC_JSON') from None
    require(len(messages)==1 and 0<len(messages[0])<=MAX_DIAGNOSTIC,
            'VERBOSE_RUST_STDOUT_NOT_UNIQUE_OR_ABSENT')
    require(all(ord(c)>=32 or c in '\n\r\t' for c in messages[0]),'VERBOSE_RUST_STDOUT_NON_TEXT')
    return messages[0]


def observed_loads(text):
    """Retain actual full search path/member association, never infer by alias."""
    require(isinstance(text,str) and 0<len(text)<=MAX_DIAGNOSTIC,'VERBOSE_LINK_TEXT_SIZE')
    lines=text.splitlines()
    require(0<len(lines)<=MAX_VERBOSE_LINES,'VERBOSE_LINK_LINE_LIMIT')
    libraries=[];loads=[];current=None;unknown_search=0;unmatched_loaded=0
    for line in lines:
        item=line.strip()
        if item.startswith('Searching ') and item!='Searching libraries':
            current=None
            if not item.endswith(':'):
                unknown_search+=1;continue
            try:
                path=builder.canonical_local_link_input(item[len('Searching '):-1])
                require(PureWindowsPath(path).suffix.lower() in {'.lib','.rlib'},'VERBOSE_SEARCH_EXTENSION')
            except (builder.BuildError,VerboseLinkError):
                unknown_search+=1;continue
            current=path;libraries.append(path)
        elif item.startswith('Loaded '):
            match=re.fullmatch(r'Loaded (.+\.(?:lib|rlib))\(([^()\r\n]+)\)',item,re.IGNORECASE)
            if not match or current is None:
                unmatched_loaded+=1;continue
            name,member=match.groups()
            filename=PureWindowsPath(current).name
            # A full loaded path must equal the observed exact search path;
            # a bare basename must match that exact current library.
            if name.casefold()!=filename.casefold():
                try: loaded=builder.canonical_local_link_input(name)
                except builder.BuildError:
                    unmatched_loaded+=1;continue
                if PureWindowsPath(loaded)!=PureWindowsPath(current):
                    unmatched_loaded+=1;continue
            if not re.fullmatch(r'[A-Za-z0-9_.+@() -]{1,240}',member):
                unmatched_loaded+=1;continue
            loads.append({'path':current,'member':member})
        elif item.startswith('Finished searching libraries'):
            current=None
    return {'libraries':libraries,'loads':loads,'unknown_search':unknown_search,
            'unmatched_loaded':unmatched_loaded,'line_count':len(lines)}


def verbose_link_facts(text):
    """Fixed aggregate-only diagnostic. No raw lines, paths or member names."""
    observed=observed_loads(text)
    standard={}
    for row in observed['loads']:
        name=PureWindowsPath(row['path']).stem.lower()
        if name in builder.STANDARD_RUNTIME_ALIAS_NAMES:
            standard[name]=standard.get(name,0)+1
    searched={}
    distinct={PureWindowsPath(x) for x in observed['libraries']}
    for path in distinct:
        name=path.stem.lower()
        if name in builder.STANDARD_RUNTIME_ALIAS_NAMES:
            searched[name]=searched.get(name,0)+1
    return {'line_count':observed['line_count'],'libraries':len(observed['libraries']),
            'unique_search_paths':len(distinct),'standard_runtime_searched_paths':searched,
            'loaded_events':len(observed['loads']),'unknown_search':observed['unknown_search'],
            'unmatched_loaded':observed['unmatched_loaded'],'standard_runtime_loaded':standard}


def alias_identity(alias):
    return {'alias':alias} if alias in builder.STANDARD_RUNTIME_ALIAS_NAMES else {
        'alias_sha256':hashlib.sha256(alias.encode('ascii')).hexdigest()}


def runtime_search_candidates(text,map_text,rsp_paths,*,require_members=True):
    # Observed search is not proof of a load on its own. Match exact actual
    # map alias first, require unique physical path and reject any conflicting
    # original RSP file of that alias. Actual member proof is separate below.
    observed=observed_loads(text)
    require(observed['libraries'] and observed['unknown_search']==0 and observed['unmatched_loaded']==0,
            'VERBOSE_SEARCH_STRUCTURE_INCOMPLETE')
    mapped=builder.link_map_runtime_aliases(map_text)
    require(mapped or not require_members,'VERBOSE_MAP_RUNTIME_MEMBERS_ABSENT')
    rows=[]
    for alias in sorted({name for name,_ in mapped}):
        searched={PureWindowsPath(p) for p in observed['libraries'] if PureWindowsPath(p).stem.lower()==alias}
        original={PureWindowsPath(p) for p in rsp_paths
                  if PureWindowsPath(p).suffix.lower()=='.lib' and PureWindowsPath(p).stem.lower()==alias}
        require(len(searched)==1 and (not original or original==searched),
                'VERBOSE_MAP_RUNTIME_PATH_NOT_UNIQUE_OR_CONFLICT '+json.dumps(
                    {**alias_identity(alias),'search_candidates':len(searched),'rsp_candidates':len(original)},sort_keys=True))
        rows.append({'alias':alias,'path':str(next(iter(searched))),
                     'members':[member for name,member in mapped if name==alias]})
    return rows


def archive_member_names(raw):
    require(isinstance(raw,bytes) and 0<len(raw)<=32*1024*1024,'VERBOSE_RUNTIME_ARCHIVE_INDEX_SIZE')
    try:names=raw.decode('utf-8-sig',errors='strict').splitlines()
    except UnicodeError:raise VerboseLinkError('VERBOSE_RUNTIME_ARCHIVE_INDEX_ENCODING') from None
    require(0<len(names)<=500000 and all(name and all(ord(c)>=32 for c in name) for name in names),
            'VERBOSE_RUNTIME_ARCHIVE_INDEX_FORMAT')
    return names


def archive_member_receipt(raw,mapped_members,*,duplicate_groups=()):
    # Every mapped basename must occur in the real exact installed archive.
    # A duplicate requires complete original object-byte and actual archive
    # dictionary evidence, not an arbitrary first matching basename.
    names=archive_member_names(raw)
    positions={}
    for index,name in enumerate(names):
        positions.setdefault(PureWindowsPath(name).name.casefold(),[]).append(index)
    require(mapped_members and len(mapped_members)==len(set(mapped_members)),
            'VERBOSE_RUNTIME_MAP_MEMBER_SET')
    groups={row['map_member']:row for row in duplicate_groups}
    require(len(groups)==len(duplicate_groups),'VERBOSE_RUNTIME_DUPLICATE_GROUP_REPEATED')
    expected_groups=set()
    for member in mapped_members:
        found=positions.get(member.casefold(),[])
        require(found,'VERBOSE_RUNTIME_MAP_MEMBER_NOT_UNIQUE_OR_ABSENT count=0 member_sha256='+hashlib.sha256(member.encode('ascii')).hexdigest())
        if len(found)>1:
            expected_groups.add(member)
            require(member in groups,'VERBOSE_RUNTIME_MAP_MEMBER_NOT_UNIQUE_OR_ABSENT count='+str(len(found))+
                    ' member_sha256='+hashlib.sha256(member.encode('ascii')).hexdigest())
            candidates=groups[member]['candidates']
            require([row['archive_index'] for row in candidates]==found and
                    all(row['original_name_sha256']==hashlib.sha256(names[row['archive_index']].encode('utf-8')).hexdigest() and
                        row['object']['size']>0 and re.fullmatch(r'[a-f0-9]{64}',row['object']['sha256']) for row in candidates),
                    'VERBOSE_RUNTIME_DUPLICATE_GROUP_CANDIDATES_CHANGED')
    require(expected_groups==set(groups),'VERBOSE_RUNTIME_DUPLICATE_GROUP_SET_CHANGED')
    return {'member_count':len(names),'matched_member_count':len(mapped_members),
            'raw_listing_sha256':hashlib.sha256(raw).hexdigest(),
            'raw_listing_size':len(raw),'duplicate_groups':list(duplicate_groups)}


def exact_archive_member_receipt(raw,mapped_members,archive_path,library_pin,alias,map_text):
    import msvc_archive_identity as identity
    names=archive_member_names(raw)
    counts={}
    for name in names:
        key=PureWindowsPath(name).name.casefold();counts[key]=counts.get(key,0)+1
    duplicates=[member for member in mapped_members if counts.get(member.casefold(),0)>1]
    groups=[]
    if duplicates:
        path=Path(archive_path)
        require(path.is_file() and path.resolve()==path and not path.is_symlink() and
                0<path.stat().st_size<=identity.MAX_ARCHIVE,'VERBOSE_DUPLICATE_ARCHIVE_ORIGINAL_REFUSED')
        archive=path.read_bytes()
        require(identity.pin(archive)==library_pin,'VERBOSE_DUPLICATE_ARCHIVE_BYTES_CHANGED')
        try:
            groups=[identity.duplicate_group(archive,names,alias,member,map_text) for member in duplicates]
        except identity.ArchiveIdentityError as exc:
            raise VerboseLinkError('VERBOSE_DUPLICATE_ARCHIVE_IDENTITY '+str(exc)) from None
    return archive_member_receipt(raw,mapped_members,duplicate_groups=groups)


def archive_member_projection(raw,mapped_members,*,duplicate_groups=()):
    """Complete ordered member identity hashes, no raw vendor build paths."""
    receipt=archive_member_receipt(raw,mapped_members,duplicate_groups=duplicate_groups)
    expected={name.casefold():name for name in mapped_members}
    duplicate_names={group['map_member'] for group in duplicate_groups}
    rows=[]
    for index,name in enumerate(archive_member_names(raw)):
        basename=PureWindowsPath(name).name.casefold()
        row={'archive_index':index,'original_name_sha256':hashlib.sha256(name.encode('utf-8')).hexdigest(),
             'basename_casefold_sha256':hashlib.sha256(basename.encode('utf-8')).hexdigest()}
        if basename in expected:
            if expected[basename] in duplicate_names:row['map_member_candidate']=expected[basename]
            else:row['matched_map_member']=expected[basename]
        rows.append(row)
    require(len(rows)==receipt['member_count'] and
            {x.get('matched_map_member',x.get('map_member_candidate')) for x in rows
             if 'matched_map_member' in x or 'map_member_candidate' in x}==set(mapped_members),
            'VERBOSE_RUNTIME_ARCHIVE_PROJECTION_CHANGED')
    return {'receipt':receipt,'ordered_member_identities':rows}


def archive_proof_facts(binding):
    membership=binding['archive_membership']
    return {**alias_identity(binding['alias']),'root':binding['input']['root'],
            'library':{'sha256':binding['input']['sha256'],'size':binding['input']['size']},
            'installed_relative_path':binding['input']['relative_path'],
            'archive_membership':{k:v for k,v in membership.items() if k!='duplicate_groups'},
            'duplicate_groups':[{'map_member_sha256':hashlib.sha256(group['map_member'].encode('ascii')).hexdigest(),
                'resolution':group['resolution'],'object_candidates':[candidate['object'] for candidate in group['candidates']],
                'mapped_symbol_count':group['mapped_symbol_count'],'unresolved_map_symbol_count':group['unresolved_map_symbol_count']}
                for group in membership['duplicate_groups']]}

def prove_runtime_link(role,rsp_raw,map_text,verbose_text,installed,known,archive_reader,observe):
    """Exact same-link RSP + complete search + map + archived member witness.

    The caller supplies only the actual pinned archive inspector/filesystem on
    its same isolated runner. No approval or output upload. Searched libraries
    are observations, not claims that all searched archives contributed code.
    """
    import rights_review_material as rights
    require(role in {'desktop','server'},'VERBOSE_ROLE')
    original_input_paths=builder.read_link_input_report(rsp_raw)
    search=observed_loads(verbose_text)
    require(search['libraries'] and search['unknown_search']==0 and search['unmatched_loaded']==0,
            'VERBOSE_SEARCH_STRUCTURE_INCOMPLETE')
    # A single original-byte hash per exact observed path on this held host.
    # The independent projection runs again, retaining every ordered event.
    cache={}
    def cached(path,root):
        key=(path,root)
        if key not in cache:cache[key]=observe(path,root)
        return cache[key]
    original_rows=rights.rsp_rows(rsp_raw,known,cached)
    search_rows=rights.project_link_input_rows(
        [{'kind':'verbose-search-library','path':p} for p in search['libraries']],known,cached)
    candidates=runtime_search_candidates(verbose_text,map_text,original_input_paths,require_members=role=='desktop')
    result=builder.link_input_records(original_input_paths+search['libraries'],installed,map_text,desktop=role=='desktop')
    runtime_bindings=result['map_runtime_alias_bindings']
    require([x['alias'] for x in candidates]==[x['alias'] for x in runtime_bindings],
            'VERBOSE_RUNTIME_BINDING_ALIAS_SET_CHANGED')
    archive_listings=[]
    for index,(item,binding) in enumerate(zip(candidates,runtime_bindings)):
        identity=rights.project_link_input_rows([{'kind':'verbose-search-library','path':item['path']}],known,cached)[0]
        inp=binding['input']
        require(item['members']==binding['members'] and identity['root']==inp['root'] and
                identity['relative_path'].casefold()==inp['relative_path'].casefold() and
                identity['file']=={'sha256':inp['sha256'],'size':inp['size']},
                'VERBOSE_RUNTIME_BINDING_LIBRARY_CHANGED')
        raw=archive_reader(index,item['path'])
        receipt=exact_archive_member_receipt(raw,item['members'],item['path'],
            {'sha256':inp['sha256'],'size':inp['size']},item['alias'],map_text)
        binding['archive_membership']={'index':index,
            'member_count':receipt['member_count'],'matched_member_count':receipt['matched_member_count'],
            'raw_listing':{'sha256':receipt['raw_listing_sha256'],'size':receipt['raw_listing_size']},
            'duplicate_groups':receipt['duplicate_groups']}
        archive_listings.append(raw)
    verbose_raw=verbose_text.encode('utf-8')
    result.update(raw_rsp=rights.file_record_bytes(rsp_raw),raw_verbose=rights.file_record_bytes(verbose_raw),
                  rsp_input_path_count=len(original_rows),verbose_search_count=len(search_rows),
                  verbose_search_unique_count=len({PureWindowsPath(p) for p in search['libraries']}))
    rights.bind_installed_inputs(original_rows+search_rows,result)
    return {'observed':result,'rsp_rows':original_rows,'search_rows':search_rows,
            'verbose_raw':verbose_raw,'archive_listings':archive_listings}
