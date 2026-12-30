"""Private exact COFF archive duplicate-member identity, never an exporter.

The official MSVC archive format's second linker member maps external symbol
names to exact file offsets of object members. Use the actual whole archive
and independently observed llvm-ar listing, not a guessed object basename.
"""
import hashlib
from pathlib import PureWindowsPath
import re
import struct


class ArchiveIdentityError(ValueError):
    pass


def require(condition,label):
    if not condition:raise ArchiveIdentityError(label)


MAX_ARCHIVE=512*1024*1024
MAX_OBJECTS=500000
MAX_SYMBOLS=4_000_000


def pin(data):
    return {'size':len(data),'sha256':hashlib.sha256(data).hexdigest()}


def _name_at(table,offset):
    require(table is not None and 0<=offset<len(table) and (offset==0 or table[offset-1]==0),
            'COFF_ARCHIVE_LONGNAME_OFFSET')
    end=table.find(b'\0',offset)
    require(end>offset,'COFF_ARCHIVE_LONGNAME_TERMINATOR')
    try:return table[offset:end].decode('utf-8',errors='strict')
    except UnicodeError:raise ArchiveIdentityError('COFF_ARCHIVE_LONGNAME_ENCODING') from None


def archive_index(raw,listing_names):
    require(isinstance(raw,bytes) and 8<len(raw)<=MAX_ARCHIVE and raw.startswith(b'!<arch>\n'),
            'COFF_ARCHIVE_SIGNATURE_OR_SIZE')
    members=[];linkers=[];longnames=None;offset=8
    while offset<len(raw):
        require(offset%2==0 and offset+60<=len(raw),'COFF_ARCHIVE_HEADER_BOUNDS')
        header=raw[offset:offset+60]
        require(header[58:60]==b'`\n' and re.fullmatch(rb'[0-9]+',header[48:58].strip()),
                'COFF_ARCHIVE_HEADER_FORMAT')
        size=int(header[48:58].strip());start=offset+60;end=start+size
        require(end<=len(raw),'COFF_ARCHIVE_MEMBER_BOUNDS')
        label=header[:16].rstrip(b' ')
        if label==b'/':
            require(not members and len(linkers)<2,'COFF_ARCHIVE_LINKER_MEMBER_ORDER')
            linkers.append(raw[start:end])
        elif label==b'//':
            require(not members and longnames is None,'COFF_ARCHIVE_LONGNAME_ORDER')
            longnames=raw[start:end]
        elif label==b'/<HYBRIDMAP>/':
            require(not members,'COFF_ARCHIVE_HYBRIDMAP_ORDER')
        else:
            if re.fullmatch(rb'/[0-9]+',label):
                name=_name_at(longnames,int(label[1:]))
            else:
                require(label.endswith(b'/') and not label.startswith(b'/'),'COFF_ARCHIVE_MEMBER_NAME_FORMAT')
                try:name=label[:-1].decode('utf-8',errors='strict')
                except UnicodeError:raise ArchiveIdentityError('COFF_ARCHIVE_MEMBER_NAME_ENCODING') from None
            require(name and all(ord(c)>=32 for c in name) and size>0 and len(members)<MAX_OBJECTS,
                    'COFF_ARCHIVE_OBJECT_MEMBER_FORMAT')
            members.append({'name':name,'offset':offset,'start':start,'end':end})
        if size%2:
            require(end<len(raw) and raw[end:end+1]==b'\n','COFF_ARCHIVE_ALIGNMENT_PAD')
        offset=end+(size%2)
    require(offset==len(raw) and len(linkers)==2 and len(members)==len(listing_names)>0,
            'COFF_ARCHIVE_LISTING_COUNT_OR_LINKER_DIRECTORY')
    # llvm-ar provides a separate ordered index. Do not equate basenames or
    # reorder entries: full vendor member-name identities must correspond.
    require(all(PureWindowsPath(row['name'])==PureWindowsPath(name)
                for row,name in zip(members,listing_names)),'COFF_ARCHIVE_LISTING_ORDER_OR_NAME_CHANGED')
    directory=linkers[1]
    require(len(directory)>=8,'COFF_ARCHIVE_SECOND_DIRECTORY_SIZE')
    n=struct.unpack_from('<I',directory,0)[0];pos=4+4*n
    require(0<n<=MAX_OBJECTS and pos+4<=len(directory),'COFF_ARCHIVE_DIRECTORY_OFFSET_COUNT')
    offsets=struct.unpack_from('<'+'I'*n,directory,4)
    symbol_count=struct.unpack_from('<I',directory,pos)[0];pos+=4
    require(0<symbol_count<=MAX_SYMBOLS and pos+2*symbol_count<=len(directory),
            'COFF_ARCHIVE_DIRECTORY_SYMBOL_COUNT')
    indices=struct.unpack_from('<'+'H'*symbol_count,directory,pos);pos+=2*symbol_count
    names=directory[pos:].split(b'\0')
    require(len(names)>symbol_count and all(names[:symbol_count]) and not any(names[symbol_count:]),
            'COFF_ARCHIVE_DIRECTORY_SYMBOL_STRINGS')
    by_offset={row['offset']:index for index,row in enumerate(members)}
    symbols={}
    for symbol,index in zip(names[:symbol_count],indices):
        require(0<index<=n and offsets[index-1] in by_offset,'COFF_ARCHIVE_DIRECTORY_SYMBOL_OFFSET')
        symbols.setdefault(symbol,set()).add(by_offset[offsets[index-1]])
    return members,symbols,hashlib.sha256(directory).hexdigest()


def map_symbols(map_text,alias,member):
    """Bound actual public MAP symbol tokens for this specific member only."""
    suffix=re.compile(r'(?i)\b'+re.escape(alias)+r'(?:\.lib)?:'+re.escape(member)+r'\s*$')
    names=set();unparsed=0
    for line in map_text.splitlines():
        if not suffix.search(line):continue
        parts=line.split()
        if len(parts)<4 or not re.fullmatch(r'[0-9a-fA-F]{4}:[0-9a-fA-F]{8,16}',parts[0]) or not re.fullmatch(r'[0-9a-fA-F]{8,16}',parts[2]):
            unparsed+=1;continue
        names.add(parts[1])
    return sorted(names),unparsed


def duplicate_group(raw,listing_names,alias,member,map_text):
    members,symbols,directory_hash=archive_index(raw,listing_names)
    observed_indexes=[index for index,name in enumerate(listing_names)
                      if PureWindowsPath(name).name.casefold()==member.casefold()]
    require(1<len(observed_indexes)<=128,'COFF_DUPLICATE_MEMBER_COUNT')
    candidates=[]
    for index in observed_indexes:
        obj=members[index]
        require(PureWindowsPath(obj['name']).name.casefold()==member.casefold(),'COFF_DUPLICATE_MEMBER_IDENTITY')
        candidates.append({'archive_index':index,'header_offset':obj['offset'],
            'original_name_sha256':hashlib.sha256(listing_names[index].encode('utf-8')).hexdigest(),
            'archive_name_sha256':hashlib.sha256(obj['name'].encode('utf-8')).hexdigest(),
            'object':pin(raw[obj['start']:obj['end']])})
    by_index={x['archive_index']:(x['object']['size'],x['object']['sha256']) for x in candidates}
    mapped,unparsed=map_symbols(map_text,alias,member)
    matches=[];resolved_indexes=set();unresolved=0
    for symbol in mapped:
        actual=symbols.get(symbol.encode('utf-8'),set())
        target=sorted(actual & set(observed_indexes))
        foreign=actual-set(observed_indexes)
        resolved=bool(target) and not foreign and len({by_index[i] for i in target})==1
        if resolved:resolved_indexes.update(target)
        else:unresolved+=1
        matches.append({'symbol_sha256':hashlib.sha256(symbol.encode('utf-8')).hexdigest(),
                        'candidate_archive_indices':target,'outside_candidate_count':len(foreign)})
    if len(set(by_index.values()))==1:
        resolution='identical-object-bytes';selected=[]
    elif mapped and not unparsed and not unresolved:
        resolution='map-symbol-directory-membership';selected=sorted(resolved_indexes)
    else:
        resolution='distinct-same-archive-candidates-review-required';selected=[]
    return {'map_member':member,'resolution':resolution,'candidates':candidates,
            'second_linker_member_sha256':directory_hash,'mapped_symbol_count':len(mapped),
            'unparsed_map_rows':unparsed,'unresolved_map_symbol_count':unresolved,
            'symbol_directory_matches':matches,'selected_archive_indices':selected}
