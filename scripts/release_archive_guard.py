#!/usr/bin/env python3
"""Fail closed on unexpected source/text-preview ZIP contents, before upload.

The native binary distribution gate stays closed. This guard supplements, never
replaces, the actual PE map/import/smoke and exact notice collector checks.
"""
import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import stat
import struct
import sys
import zipfile
import zlib

import collect_notices
import collect_portable_provenance_notices as portable_notices
import verify_pe_imports

TARGET = 'x86_64-pc-windows-msvc'
EXES = ('relayhush-desktop.exe', 'relayhush-server.exe')
TEXT_ROOTS = ('LICENSE', 'WINDOWS-TEXT-PREVIEW.md',
              'relayhush-desktop.reviewed-dlls.txt', 'relayhush-server.reviewed-dlls.txt')
NOTICE_INDEX = 'third-party/crate-notice-index.json'
RUST_COPYRIGHTS = {'COPYRIGHT.html', 'COPYRIGHT-library.html'}
SOURCE_ROOT_FILES = {'.gitattributes','.gitignore','AGENTS.md','CHANGELOG.md','DESIGN.md',
                     'Cargo.lock','Cargo.toml','LICENSE','README.md','SETUP-VOICE-WINDOWS.cmd'}
SOURCE_ROOT_DIRS = {'.github','crates','deploy','docs','scripts','tools'}
SOURCE_SUFFIXES = {'.rs', '.toml', '.md', '.py', '.yml', '.yaml', '.json', '.ps1',
                   '.csv', '.lock', '.svg', '.sh', '.txt', '.html'}
# Already inspected real private-fixture pixels from the GPUI acceptance ledger.
GPUI_SHOWCASE_PNG = {
    'docs/gpui-screens/conversation-narrow-ru.png': 'ff2b4bacea3ecc3720f18a0c2dd19634416915a65a8d8f8f6b3aff742d192b01',
    'docs/gpui-screens/conversation-ru.png': '3a2b968a33c4ef9d73c1f44873981e354fd52b1f5618bbef0caf20c5c499f002',
    'docs/gpui-screens/join-ru.png': 'd20704aa300f0e456404960fe43930e9549b3b196a4908e9a57437d4cf3bb78c',
    'docs/gpui-screens/settings-light-en.png': '696f739dc4bb8719e9f2a4437c06a5fc3e724fda2f0c423a5547a8759b88dabd',
    'docs/gpui-screens/voice-connected-ru.png': '7180968f62167815bb7e04d25058731bbae84e3feb90b335f196754caab99513',
}
GPUI_FIXTURE_CS = '50ab5786c5f0a2866d8794bb139c6400fe5d0d950d55661da78e295707b39e92'
FORBIDDEN_SUFFIXES = {'.exe', '.dll', '.lib', '.a', '.so', '.dylib', '.obj', '.o',
                      '.rlib', '.rmeta', '.pdb', '.msi', '.sys', '.bin', '.zip',
                      '.7z', '.rar', '.tar', '.tgz', '.gz', '.bz2', '.xz', '.cab',
                      '.iso', '.jar', '.wasm', '.class', '.deb', '.rpm'}
ARCHIVE_MAGICS = (b'PK\x03\x04', b'PK\x05\x06', b'PK\x07\x08', b'!<arch>\n',
                  b'!<thin>\n', b'\x7fELF', b'\x1f\x8b\x08', b'\xfd7zXZ\x00',
                  b'7z\xbc\xaf\x27\x1c', b'Rar!\x1a\x07', b'\xca\xfe\xba\xbe',
                  b'\xcf\xfa\xed\xfe', b'\xfe\xed\xfa\xcf', b'\x00asm',
                  b'MSCF\x00\x00\x00\x00')
MAX_MEMBER = 64 * 1024 * 1024
MAX_TOTAL = 256 * 1024 * 1024
MAX_ENTRIES = 15000
SAFE_COMPONENT = re.compile(r'[A-Za-z0-9._+@() -]+')
RESERVED = re.compile(r'(?i)^(?:CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\.|$)')
SHA256 = re.compile(r'[a-f0-9]{64}')


def require(value, explanation):
    if not value:
        raise ValueError(explanation)


def safe_path(name):
    """Portable relative paths only; no normalization of questionable names."""
    require(isinstance(name, str) and name and len(name) <= 1024, 'empty/long archive path')
    path = name[:-1] if name.endswith('/') else name
    parts = path.split('/')
    require(all(p.casefold() not in ('', '.', '..', '.git') and SAFE_COMPONENT.fullmatch(p)
                and not p.endswith((' ', '.')) and not RESERVED.match(p) for p in parts),
            f'unsafe archive path: {name!r}')
    return path


def zip_inventory(archive):
    """Validate metadata before decoding any members; include directories in collision checks."""
    infos = archive.infolist()
    require(0 < len(infos) <= MAX_ENTRIES, 'invalid archive entry count')
    total = 0
    files, dirs = {}, set()
    seen = set()
    for info in infos:
        require(info.orig_filename == info.filename, 'NUL/truncated archive entry name')
        name = safe_path(info.filename)
        require(name.casefold() not in seen, f'duplicate/case-colliding archive path: {name}')
        seen.add(name.casefold())
        unix_type = stat.S_IFMT(info.external_attr >> 16)
        require(unix_type in (0, stat.S_IFDIR if info.is_dir() else stat.S_IFREG),
                f'nonregular or symlink archive entry: {name}')
        require(not info.external_attr & 0x400, f'reparse-point archive entry: {name}')
        require(not info.flag_bits & 1 and info.compress_type in (zipfile.ZIP_STORED, zipfile.ZIP_DEFLATED),
                f'encrypted or unsupported ZIP entry: {name}')
        require(0 <= info.file_size <= MAX_MEMBER, f'oversized ZIP entry: {name}')
        total += info.file_size
        require(total <= MAX_TOTAL, 'oversized archive contents')
        if info.is_dir():
            require(info.file_size == 0, f'nonempty directory entry: {name}')
            dirs.add(name)
        else:
            files[name] = info
    parents = {str(parent) for name in files for parent in PurePosixPath(name).parents if str(parent) != '.'}
    aliases = {}
    for path in set(files) | parents:
        folded = path.casefold()
        require(folded not in aliases or aliases[folded] == path, f'case-colliding implicit directory: {path}')
        aliases[folded] = path
    require(not (set(files) & parents) and dirs <= parents, 'file/directory conflict or unexpected empty directory')
    return files


def read_member(archive, files, name):
    require(name in files, f'missing archive entry: {name}')
    raw = archive.read(files[name])  # ZIP implements CRC checks and declared size.
    require(len(raw) == files[name].file_size, f'archive size mismatch: {name}')
    return raw


def check_text(raw, name):
    """All allowed non-image/non-PE files are text, not disguised payloads."""
    require(not raw.startswith(b'MZ') and not any(m in raw for m in ARCHIVE_MAGICS),
            f'executable/archive signature in text entry: {name}')
    # A legitimate text notice can say "MZ"; reject embedded PE only when its
    # actual DOS header offset resolves to a PE signature (plus NUL control checks).
    start = raw.find(b'MZ')
    while start >= 0:
        if start + 64 <= len(raw):
            offset = struct.unpack_from('<I', raw, start+60)[0]
            require(not (64 <= offset and start + offset + 4 <= len(raw)
                         and raw[start+offset:start+offset+4] == b'PE\x00\x00'),
                    f'embedded PE in text entry: {name}')
        start = raw.find(b'MZ', start+2)
    try:
        text = raw.decode('utf-8-sig')
    except UnicodeDecodeError as exc:
        raise ValueError(f'non-UTF-8 binary entry: {name}') from exc
    require(not any(ord(ch) < 32 and ch not in '\t\n\r\f' for ch in text),
            f'binary control character in text entry: {name}')
    return text


def check_png(raw, name):
    """Parse complete PNG framing, CRCs and basic raster requirements."""
    require(raw.startswith(b'\x89PNG\r\n\x1a\n'), f'invalid PNG signature: {name}')
    # Standard sRGB chromaticities and white RGB background are the exact
    # non-pixel bytes emitted by the eight native GUI captures. No free-form
    # text/profile/time fields or arbitrary metadata are permitted.
    allowed_colors = {b'cHRM':struct.pack('>8I',31270,32900,64000,33000,30000,60000,15000,6000),
                      b'bKGD':struct.pack('>3H',255,255,255)}
    seen_colors=set()
    saw_idat=False
    offset = 8
    first = True
    image_data = bytearray()
    row_bytes = height = 0
    while offset+12 <= len(raw):
        size = struct.unpack_from('>I', raw, offset)[0]
        end = offset+12+size
        require(end <= len(raw), f'truncated PNG chunk: {name}')
        kind, payload = raw[offset+4:offset+8], raw[offset+8:end-4]
        require(re.fullmatch(b'[A-Za-z]{4}', kind) and
                zlib.crc32(kind+payload)&0xffffffff == struct.unpack_from('>I',raw,end-4)[0],
                f'invalid PNG chunk: {name}')
        if first:
            require(kind == b'IHDR' and size == 13, f'PNG missing IHDR: {name}')
            width,height,depth,color,compression,filter_method,interlace = struct.unpack('>IIBBBBB',payload)
            require(0 < width <= 8192 and 0 < height <= 8192 and depth == 8 and color in (2,6)
                    and (compression,filter_method,interlace)==(0,0,0), f'unreviewed PNG raster profile: {name}')
            row_bytes=1+width*(3 if color==2 else 4)
            require(row_bytes*height <= MAX_MEMBER, f'oversized decoded PNG: {name}')
            first = False
        elif kind in allowed_colors:
            require(not saw_idat and kind not in seen_colors and payload==allowed_colors[kind],
                    f'unreviewed PNG color metadata: {name}')
            seen_colors.add(kind)
        else:
            require(kind in (b'IDAT',b'IEND'), f'unreviewed PNG chunk (only raster allowed): {name}')
        if kind == b'IDAT':
            saw_idat=True
            image_data.extend(payload)
        if kind == b'IEND':
            require(size == 0 and image_data and end == len(raw), f'PNG missing pixels or trailing payload: {name}')
            # Only the existing noninterlaced RGB/RGBA screenshot raster profile;
            # bounded exact decompression rejects extra compressed messages/payloads.
            inflater=zlib.decompressobj()
            try: pixels=inflater.decompress(image_data,row_bytes*height+1)
            except zlib.error as exc:raise ValueError(f'bad PNG compressed pixels: {name}') from exc
            require(inflater.eof and not inflater.unused_data and not inflater.unconsumed_tail
                    and len(pixels)==row_bytes*height and all(pixels[i] <= 4 for i in range(0,len(pixels),row_bytes)),
                    f'invalid PNG raster or trailing compressed payload: {name}')
            return
        offset = end
    raise ValueError(f'PNG missing IEND: {name}')


def check_brand_icon(raw, name):
    """Only our reviewed original pixels, with no gaps, metadata or trailing payload."""
    sizes = [16,20,24,30,32,36,40,48,60,64,72,80,96,128,256]
    require(len(raw) >= 6 + len(sizes)*16 and raw[:6] == struct.pack('<HHH',0,1,len(sizes)), 'invalid icon header')
    pos = 6 + len(sizes)*16
    for i, size in enumerate(sizes):
        w,h,n,z,planes,depth,length,offset = struct.unpack_from('<BBBBHHII',raw,6+16*i)
        require((w or 256,h or 256,n,z,planes,depth,offset)==(size,size,0,0,1,32,pos)
                and pos+length<=len(raw), 'invalid icon entry')
        png = raw[pos:pos+length]
        check_png(png,name)
        require(struct.unpack_from('>IIBB',png,16)==(size,size,8,6),'invalid icon raster')
        pos+=length
    require(pos==len(raw),'trailing icon data')


def is_notice(path):
    name = PurePosixPath(path).name.upper()
    return (collect_notices.named_notice(PurePosixPath(path))
            or name == 'ANGLE-LICENSE'
            or path in ('fonts/Hack-Regular.txt','fonts/OFL.txt','fonts/UFL.txt',
                        'fonts/emoji-icon-font-mit-license.txt')
            or path == 'embedded/SQLite-public-domain-notice.txt'
            or bool(re.fullmatch(r'embedded/api_(?:angle_scripts_(?:egl|gl)_angle_ext|egl_api_egl|xml_(?:gl|glx|wgl))\.xml\.notice\.txt',path)))


def known_forbidden(name):
    return PurePosixPath(name).suffix.lower() in FORBIDDEN_SUFFIXES


def verify_source(archive, prefix):
    safe_path(prefix)
    require('/' not in prefix, 'source prefix must be one root directory')
    files = zip_inventory(archive)
    for name in files:
        require(name.startswith(prefix+'/'), f'source entry outside exact prefix: {name}')
        path = name[len(prefix)+1:]
        root=path.split('/',1)[0]
        require(path in SOURCE_ROOT_FILES or '/' in path and root in SOURCE_ROOT_DIRS,
                f'unreviewed source root: {name}')
        require(not known_forbidden(path), f'forbidden source member suffix: {name}')
        raw = read_member(archive, files, name)
        if path == 'crates/desktop/assets/relayhush.ico':
            require(hashlib.sha256(raw).hexdigest()=='476be866f97eda4578f5f3259f3e76eaa3e2f9c2bfdd4ffd01fded70fe6b837a', 'changed Windows application icon')
            check_brand_icon(raw,name)
        elif path in GPUI_SHOWCASE_PNG:
            require(hashlib.sha256(raw).hexdigest()==GPUI_SHOWCASE_PNG[path],f'changed GPUI showcase image: {name}')
            check_png(raw,name)
        elif path.startswith('docs/screenshots/') and path.endswith('.png'):
            check_png(raw,name)
        else:
            suffix = PurePosixPath(path).suffix.lower()
            approved_codec_patch = path == 'tools/native-sdk/patches/no-g722-builtins.patch' and hashlib.sha256(raw).hexdigest() == '9aeb0e35155819d8ef97712de5da261734f1538a3c9bd69e505c8bc189bb4e5e'
            approved_test_window = path == 'scripts/windows_gpui_owned_pattern.cs' and hashlib.sha256(raw).hexdigest()==GPUI_FIXTURE_CS
            require(suffix in SOURCE_SUFFIXES or approved_codec_patch or approved_test_window or path in ('.gitattributes','.gitignore','LICENSE')
                    or path in ('SETUP-VOICE-WINDOWS.cmd','tools/voice-setup/Wizard.cs')
                    or path in ('tools/native-notices/notice-sources/from-variants-apache-candidate/from_variants/Cargo.toml.orig',
                                'tools/native-notices/notice-sources/from-variants-apache-candidate/from_variants_impl/Cargo.toml.orig')
                    or path.startswith('tools/native-notices/notice-sources/') and is_notice(path.removeprefix('tools/native-notices/notice-sources/'))
                    or path.startswith('scripts/notice-sources/') and is_notice(path[len('scripts/notice-sources/'):]),
                    f'unapproved source member type: {name}')
            check_text(raw,name)
    require({prefix+'/'+p for p in ('Cargo.toml','Cargo.lock','LICENSE','README.md')} <= set(files), 'source archive missing required workspace files')
    print(f'SOURCE_ARCHIVE_GUARD_PASS {len(files)} regular files (source/text and reviewed raster paths only)')


def strict_json(raw, label):
    def pairs(items):
        result = {}
        for key,val in items:
            require(key not in result, f'duplicate JSON key in {label}: {key}')
            result[key] = val
        return result
    return json.loads(raw, object_pairs_hook=pairs)


def check_pe(raw,name):
    require(len(raw)>=70 and raw.startswith(b'MZ'),f'not a PE executable: {name}')
    offset=struct.unpack_from('<I',raw,60)[0]
    require(64 <= offset <= len(raw)-6 and raw[offset:offset+4]==b'PE\0\0'
            and struct.unpack_from('<H',raw,offset+4)[0]==0x8664,f'not x64 PE: {name}')


def exe_evidence(raw, name):
    check_pe(raw,name)
    return {'sha256':hashlib.sha256(raw).hexdigest(),'size':len(raw)}


def verify_pinned_snapshot_rows(packages, audit):
    """Independent original registry legal texts from this checkout, not Windows index declarations."""
    expected={(x['name'],x['version']):x for x in audit.get('registry_snapshot_packages',[])}
    if not expected:return # synthetic/earlier scopes have no snapshot roster
    snapshots=collect_notices.read_registry_snapshot_lock(Path(__file__).resolve().parent)
    indexed={(x['name'],x['version']):x for x in packages}
    for key,row in expected.items():
        require(key in snapshots and key in indexed,'missing pinned registry snapshot package: '+str(key))
        snap=snapshots[key];actual=indexed[key]
        require(all(snap[k]==row[k] for k in ('name','version','checksum','license')),'reviewed registry snapshot graph metadata differs: '+str(key))
        pinned={f['crate_path']:f['sha256'] for f in snap['files']}
        notices={f['path']:f['sha256'] for f in actual['notice_files']}
        require(all(notices.get(name)==digest for name,digest in pinned.items()),'original registry snapshot notice does not match independent pinned bytes: '+str(key))
        proof=actual.get('registry_snapshot',{})
        wanted={'crate_download_url':snap['crate_download_url'],'crate_revision':snap['crate_revision'],'path_in_vcs':snap['path_in_vcs'],'original_archive_sha256':snap['checksum'],'snapshot_files':[{'path':f['crate_path'],'sha256':f['sha256']} for f in snap['files']]}
        if 'crate_vcs_dirty' in snap:wanted['crate_vcs_dirty']=snap['crate_vcs_dirty']
        require(proof==wanted,'original registry snapshot provenance differs: '+str(key))


def verify_text(archive, evidence, audit, *, portable_provenance=False):
    files = zip_inventory(archive)
    require(set(evidence)=={'schema','executables'} and evidence['schema']==1
            and set(evidence['executables'])==set(EXES), 'missing exact two-EXE build evidence')
    expected = set(TEXT_ROOTS) | set(EXES) | {NOTICE_INDEX,'third-party/rust-toolchain/rustc-version.txt'}
    for name in EXES:
        require(exe_evidence(read_member(archive,files,name),name)==evidence['executables'][name],
                f'archive executable does not match verified build: {name}')
    index = strict_json(check_text(read_member(archive,files,NOTICE_INDEX), NOTICE_INDEX), NOTICE_INDEX)
    require(index['scope'].startswith('reviewed Windows text-only') and index['target']==TARGET
            and index['host']==TARGET, 'not reviewed actual Windows text notice scope')
    packages = index['packages']
    if portable_provenance:
        snap_rows = [p for p in packages if (p['name'], p['version']) == portable_notices.SNAP]
        require(len(snap_rows) == 1 and snap_rows[0]['notice_files'] == [{'path': 'COPYING', 'sha256': portable_notices.NOTICE_SHA}], 'missing exact reviewed original snap notice')
    audit_rows = [{'name':p['name'],'version':p['version'],'checksum':p['crate_checksum'],
                   'license':p['license_expression']} for p in packages]
    require(len({(p['name'],p['version']) for p in packages}) == len(packages), 'duplicate notice package')
    collect_notices.verify_audit_graph(audit_rows,audit,host=TARGET)
    verify_pinned_snapshot_rows(packages,audit)
    hashes = {}
    def add_hash(name,digest):
        require(name not in expected and SHA256.fullmatch(digest), f'duplicate or invalid notice hash: {name}')
        expected.add(name)
        hashes[name]=digest
    for p in packages:
        identifier=f"{p['name']}-{p['version']}"
        require(safe_path(identifier)==identifier and '/' not in identifier, 'bad notice package identifier')
        require(bool(p['notice_files']),f'no notice files for {identifier}')
        for notice in p['notice_files']:
            relative=notice['path']
            require(safe_path(relative)==relative and not known_forbidden(relative) and is_notice(relative),
                    f'unreviewed notice member type: {relative}')
            add_hash(f'third-party/rust/{identifier}/{relative}',notice['sha256'])
    require({p['path'] for p in index['rust_toolchain']}==RUST_COPYRIGHTS,
            'missing/unreviewed Rust toolchain copyright')
    for p in index['rust_toolchain']:
        add_hash('third-party/rust-toolchain/'+p['path'],p['sha256'])
    require(set(files)==expected, f'text ZIP file manifest differs: missing={sorted(expected-set(files))}, extra={sorted(set(files)-expected)}')
    for name in sorted(expected-set(EXES)):
        raw=read_member(archive,files,name)
        text=check_text(raw,name)
        if name.endswith('.reviewed-dlls.txt'):
            lines=text.splitlines()
            require(lines==verify_pe_imports.verify(text,text),f'invalid reviewed DLL list: {name}')
        if name == 'third-party/rust-toolchain/rustc-version.txt':
            version=check_text(raw,name)
            require(all(f'{key}: {audit["rustc"][key]}' in version.splitlines()
                        for key in ('release','commit-hash')) and f'host: {TARGET}' in version.splitlines(),
                    'Rust toolchain notice provenance mismatch')
        if name in hashes:
            require(hashlib.sha256(raw).hexdigest()==hashes[name],f'notice checksum mismatch: {name}')
    print(f'TEXT_ARCHIVE_GUARD_PASS {len(files)} regular files; exact approved graph, two x64 PE build hashes and all indexed notice hashes')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='command',required=True)
    source=sub.add_parser('source');source.add_argument('archive',type=Path);source.add_argument('--prefix',required=True)
    text=sub.add_parser('text');text.add_argument('archive',type=Path);text.add_argument('--evidence',required=True,type=Path)
    audit_opts=text.add_mutually_exclusive_group()
    audit_opts.add_argument('--audit',type=Path,default=Path(__file__).with_name('notice-scope-lock.json'))
    audit_opts.add_argument('--portable-provenance',action='store_true',help='derive exact reviewed audit from checkout, never from Windows job output')
    build=sub.add_parser('build-evidence');build.add_argument('--desktop',required=True,type=Path);build.add_argument('--server',required=True,type=Path)
    build.add_argument('--out',required=True,type=Path)
    args=parser.parse_args()
    try:
        if args.command=='build-evidence':
            evidence={'schema':1,'executables':{name:exe_evidence(path.read_bytes(),name)
                       for name,path in zip(EXES,(args.desktop,args.server))}}
            with args.out.open('x',encoding='utf-8') as out:
                json.dump(evidence,out,indent=2);out.write('\n')
        else:
            with zipfile.ZipFile(args.archive) as archive:
                if args.command=='source':
                    verify_source(archive,args.prefix)
                else:
                    audit = (portable_notices.derived_audit(Path(__file__).resolve().parent)
                             if args.portable_provenance else strict_json(args.audit.read_bytes(),'notice scope lock'))
                    verify_text(archive,strict_json(args.evidence.read_bytes(),'build evidence'),audit,
                                portable_provenance=args.portable_provenance)
    except (ValueError,OSError,KeyError,TypeError,RuntimeError,zipfile.BadZipFile) as exc:
        print(f'RELEASE_ARCHIVE_BLOCKED: {exc}',file=sys.stderr)
        return 1
    return 0


if __name__=='__main__':raise SystemExit(main())
