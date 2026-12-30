"""Private actual MSVC /VERBOSE:LIB observation from pinned rustc diagnostics.

No upload, arbitrary library discovery, or independent approval. The linker
report body and all path/member rows remain private unless a separately
validated normalized source/text projection is prepared.
"""
import hashlib
import json
from pathlib import PureWindowsPath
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


def runtime_search_candidates(text,map_text,rsp_paths):
    # Observed search is not proof of a load on its own. Match exact actual
    # map alias first, require unique physical path and reject any conflicting
    # original RSP file of that alias. Actual member proof is separate below.
    observed=observed_loads(text)
    require(observed['libraries'] and observed['unknown_search']==0 and observed['unmatched_loaded']==0,
            'VERBOSE_SEARCH_STRUCTURE_INCOMPLETE')
    mapped=builder.link_map_runtime_aliases(map_text)
    require(mapped,'VERBOSE_MAP_RUNTIME_MEMBERS_ABSENT')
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


def archive_member_receipt(raw,mapped_members):
    # llvm-ar t from the pinned inspector enumerates the real exact installed
    # archive. Map member basenames must occur once, not merely resemble a
    # directory/file or a guessed runtime library. Keep full original-list pin.
    require(isinstance(raw,bytes) and 0<len(raw)<=32*1024*1024,'VERBOSE_RUNTIME_ARCHIVE_INDEX_SIZE')
    try:names=raw.decode('utf-8-sig',errors='strict').splitlines()
    except UnicodeError:raise VerboseLinkError('VERBOSE_RUNTIME_ARCHIVE_INDEX_ENCODING') from None
    require(0<len(names)<=500000 and all(name and all(ord(c)>=32 for c in name) for name in names),
            'VERBOSE_RUNTIME_ARCHIVE_INDEX_FORMAT')
    counts={}
    for name in names:
        base=PureWindowsPath(name).name.casefold()
        counts[base]=counts.get(base,0)+1
    require(mapped_members and len(mapped_members)==len(set(mapped_members)),
            'VERBOSE_RUNTIME_MAP_MEMBER_SET')
    for member in mapped_members:
        count=counts.get(member.casefold(),0)
        require(count==1,'VERBOSE_RUNTIME_MAP_MEMBER_NOT_UNIQUE_OR_ABSENT count='+str(count)+
                ' member_sha256='+hashlib.sha256(member.encode('ascii')).hexdigest())
    return {'member_count':len(names),'matched_member_count':len(mapped_members),
            'raw_listing_sha256':hashlib.sha256(raw).hexdigest(),
            'raw_listing_size':len(raw)}
