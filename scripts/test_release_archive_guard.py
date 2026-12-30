import hashlib
import io
import json
from pathlib import Path
import struct
import unittest
import warnings
import zipfile
import zlib

import release_archive_guard as guard

def sha(raw):return hashlib.sha256(raw).hexdigest()

def pe(data=b'one'):
    header=bytearray(88)
    header[:2]=b'MZ';struct.pack_into('<I',header,0x3c,64);header[64:68]=b'PE\x00\x00';struct.pack_into('<H',header,68,0x8664)
    return bytes(header)+data

def png():
    def chunk(name,payload):
        return struct.pack('>I',len(payload))+name+payload+struct.pack('>I',zlib.crc32(name+payload)&0xffffffff)
    return b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',1,1,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(b'\x00\x00\x00\x00'))+chunk(b'IEND',b'')

def zipfile_for(entries):
    raw=io.BytesIO()
    with zipfile.ZipFile(raw,'w') as archive:
        with warnings.catch_warnings():
            warnings.simplefilter('ignore',UserWarning)
            for name,data in entries:archive.writestr(name,data)
    raw.seek(0)
    return zipfile.ZipFile(raw)

class ArchiveTests(unittest.TestCase):
    def test_only_reviewed_color_metadata_in_real_ux_screenshots(self):
        def chunk(name,payload):
            return struct.pack('>I',len(payload))+name+payload+struct.pack('>I',zlib.crc32(name+payload)&0xffffffff)
        rgb=chunk(b'cHRM',struct.pack('>8I',31270,32900,64000,33000,30000,60000,15000,6000))
        white=chunk(b'bKGD',struct.pack('>3H',255,255,255))
        start=png()[:33];tail=png()[33:]
        guard.check_png(start+rgb+white+tail, 'verified screenshot')
        for other in (rgb+rgb,chunk(b'bKGD',b'abcdef'),chunk(b'cHRM',bytes(32)),chunk(b'tEXt',b'comment'),white+white):
            with self.subTest(other=other[:8]),self.assertRaises(ValueError):
                guard.check_png(start+other+tail,'unexpected data')
    def source(self, extras=()):
        with zipfile_for([('relayhush-0.1.0-alpha.3/',b''),('relayhush-0.1.0-alpha.3/Cargo.toml',b'[workspace]\n'),('relayhush-0.1.0-alpha.3/Cargo.lock',b'lock'),('relayhush-0.1.0-alpha.3/LICENSE',b'license'),('relayhush-0.1.0-alpha.3/README.md',b'readme'),('relayhush-0.1.0-alpha.3/docs/screenshots/example.png',png()),*extras]) as z:
            return guard.verify_source(z,'relayhush-0.1.0-alpha.3')
    def test_new_gpui_showcase_accepts_only_reviewed_images_and_one_original_fixture(self):
        root=Path(__file__).resolve().parents[1];prefix='relayhush-0.1.0-alpha.3/'
        for name in ['conversation-ru','conversation-narrow-ru','settings-light-en','join-ru']:
            path='docs/gpui-screens/'+name+'.png';raw=(root/path).read_bytes()
            self.source([(prefix+path,raw)])
            with self.assertRaises(ValueError):self.source([(prefix+path, png())])
        cs='scripts/windows_gpui_owned_pattern.cs';raw=(root/cs).read_bytes()
        self.source([(prefix+cs,raw)])
        for k,r in [(cs,raw+b' '),('scripts/arbitrary.cs',raw),('docs/gpui-screens/unknown.png',png())]:
            with self.assertRaises(ValueError):self.source([(prefix+k,r)])
    def test_source_valid(self):self.source()
    def test_exact_native_source_legal_text_and_manifest_original_are_source_only(self):
        base='relayhush-0.1.0-alpha.3/tools/native-notices/notice-sources/'
        prefix='from-variants-apache-candidate/from_variants/'
        self.source([(base+prefix+'Cargo.toml.orig',b'[package]\nname="from_variants"\n'),(base+'vendor/approved/LICENSE',b'Permissive license text\n')])
        for path,body in [(prefix+'other.orig',b'not reviewed'),(prefix+'Cargo.toml.orig',b'MZ'+b'\x00'*32),(prefix+'wrapper.msi',b'package')]:
            with self.assertRaises(ValueError):self.source([(base+path,body)])
    def test_specific_design_document_and_reviewed_codec_patch(self):
        prefix='relayhush-0.1.0-alpha.3/'
        patch='tools/native-sdk/patches/no-g722-builtins.patch'
        raw=(guard.Path(guard.__file__).resolve().parents[1]/patch).read_bytes()
        self.source([(prefix+'DESIGN.md', b'# Native design'),(prefix+patch,raw)])
        for name,value in [('OTHER.md',b'text'),('tools/native-sdk/patches/other.patch',raw),(patch,raw+b'x'),(patch,pe())]:
            with self.subTest(name=name),self.assertRaises(ValueError):self.source([(prefix+name,value)])
    def test_source_forbidden(self):
        for name,data in [('docs/foo.exe',b'plain text'),('docs/foo.md',pe()),('docs/foo.md',b'text\nPK\x03\x04\x00'),('docs/screenshots/bad.png',png()+pe()),('docs/foo.elf',b'\x7fELF'),('../escape.txt',b'x'),('a\\b.txt',b'x'),('con.txt',b'x'),('foo.md:evil',b'x'),('docs/foo.unknown',b'x'),('target/foo.rs',b'fn main(){}'),('docs/.git/config',b'x'),('Cargo.toml',b'[workspace]'),('cargo.toml',b'[workspace]')]:
            with self.subTest(name=name),self.assertRaises(ValueError):self.source([('relayhush-0.1.0-alpha.3/'+name,data)])
    def test_source_png_arbitrary_chunk(self):
        raw=png()
        name=b'tEXt';data=b'archive\0PK\x03\x04'
        chunk=struct.pack('>I',len(data))+name+data+struct.pack('>I',zlib.crc32(name+data)&0xffffffff)
        with self.assertRaises(ValueError):self.source([('relayhush-0.1.0-alpha.3/docs/screenshots/embedded.png',raw[:-12]+chunk+raw[-12:])])
    def test_source_symlink(self):
        info=zipfile.ZipInfo('relayhush-0.1.0-alpha.3/danger.md');info.create_system=3;info.external_attr=0o120777<<16
        with self.assertRaises(ValueError):self.source([(info,b'../../file')])

    def setUp(self):
        self.payload={name:pe(name.encode()) for name in guard.EXES}
        self.payload.update({name:(b'kernel32.dll\n' if name.endswith('.reviewed-dlls.txt') else b'Plain reviewed text\n') for name in guard.TEXT_ROOTS})
        notice=b'Original notice\n';copyright=b'Copyright\n';version=b'rustc 1.101.0\nrelease: 1.101.0\ncommit-hash: abc\nhost: x86_64-pc-windows-msvc\n'
        self.payload['third-party/rust/demo-1.0.0/LICENSE']=notice
        self.payload['third-party/rust-toolchain/COPYRIGHT.html']=copyright
        self.payload['third-party/rust-toolchain/COPYRIGHT-library.html']=copyright
        self.payload['third-party/rust-toolchain/rustc-version.txt']=version
        self.index={'scope':'reviewed Windows text-only','target':guard.TARGET,'host':guard.TARGET,
                    'packages':[{'name':'demo','version':'1.0.0','crate_checksum':'a'*64,'license_expression':'MIT','notice_files':[{'path':'LICENSE','sha256':sha(notice)}]}],
                    'rust_toolchain':[{'path':name,'sha256':sha(copyright)} for name in ('COPYRIGHT.html','COPYRIGHT-library.html')]}
        self.audit={'rustc':{'release':'1.101.0','commit-hash':'abc'},'packages':[{'name':'demo','version':'1.0.0','checksum':'a'*64,'license':'MIT'}],'host_graph_variants':{guard.TARGET:{'add':[],'remove':[]}}}
        self.evidence={'schema':1,'executables':{name:{'sha256':sha(self.payload[name]),'size':len(self.payload[name])} for name in guard.EXES}}
    def text(self, extras=(), *, portable=False):
        entries={**self.payload,'third-party/crate-notice-index.json':json.dumps(self.index).encode()}
        with zipfile_for([*entries.items(),*extras]) as z:guard.verify_text(z,self.evidence,self.audit,portable_provenance=portable)
    def test_text_valid(self):self.text()
    def test_portable_requires_actual_pinned_snap_notice(self):
        from pathlib import Path
        from collect_portable_provenance_notices import SNAP_ENTRY, NOTICE_SHA
        with self.assertRaises(ValueError):self.text(portable=True)
        raw=(Path(__file__).parent/SNAP_ENTRY['files'][0]['local_path']).read_bytes()
        self.audit['packages'].append({k:SNAP_ENTRY[k] for k in ('name','version','checksum','license')})
        self.index['packages'].append({'name':'snap','version':'1.1.1','crate_checksum':SNAP_ENTRY['checksum'],'license_expression':'BSD-3-Clause','notice_files':[{'path':'COPYING','sha256':NOTICE_SHA}]})
        path='third-party/rust/snap-1.1.1/COPYING'
        self.payload[path]=raw
        self.text(portable=True)
        self.payload[path]=b'forged notice and matching index hash'
        self.index['packages'][-1]['notice_files'][0]['sha256']=sha(self.payload[path])
        with self.assertRaises(ValueError):self.text(portable=True)
    def test_turn_new_original_registry_notices_are_independently_pinned(self):
        from pathlib import Path
        from collect_notices import read_registry_snapshot_lock
        scripts=Path(__file__).parent
        snapshots=read_registry_snapshot_lock(scripts)
        self.audit['registry_snapshot_packages']=[]
        for key in (('ring','0.17.14'),('getrandom','0.2.17')):
            entry=snapshots[key]; meta={k:entry[k] for k in ('name','version','checksum','license')}
            self.audit['packages'].append(meta);self.audit['registry_snapshot_packages'].append(meta)
            proof={'crate_download_url':entry['crate_download_url'],'crate_revision':entry['crate_revision'],'path_in_vcs':entry['path_in_vcs'],'original_archive_sha256':entry['checksum'],'crate_vcs_dirty':entry['crate_vcs_dirty'],'snapshot_files':[{'path':f['crate_path'],'sha256':f['sha256']} for f in entry['files']]}
            self.index['packages'].append({'name':entry['name'],'version':entry['version'],'crate_checksum':entry['checksum'],'license_expression':entry['license'],'notice_files':proof['snapshot_files'].copy(),'registry_snapshot':proof})
            for f in entry['files']:self.payload[f"third-party/rust/{entry['name']}-{entry['version']}/{f['crate_path']}"]=(scripts/f['local_path']).read_bytes()
        self.text()
        ring=next(x for x in self.index['packages'] if x['name']=='ring');notice=ring['notice_files'][0];path='third-party/rust/ring-0.17.14/'+notice['path'];original=self.payload[path];original_sha=notice['sha256']
        self.payload[path]=b'forged notice with internally matching index';notice['sha256']=sha(self.payload[path])
        with self.assertRaisesRegex(ValueError,'independent pinned bytes'):self.text()
        self.payload[path]=original;notice['sha256']=original_sha
        ring['registry_snapshot']['crate_vcs_dirty']=False
        with self.assertRaisesRegex(ValueError,'provenance differs'):self.text()
    def test_text_swapped_pe(self):
        self.payload[guard.EXES[0]]=pe(b'replaced')
        with self.assertRaises(ValueError):self.text()
    def test_text_extra_file(self):
        for name,data in [('extra.exe',pe()),('third-party/rust/demo-1.0.0/LICENSE.dll',b'license'),('third-party/rust/demo-1.0.0/COPYING',b'license'),('dist/extra.obj',b'x'),('unknown.zip',b'x'),('relayhush-desktop.exe',pe()),('LICENSE/../evil',b'x')]:
            with self.subTest(name=name),self.assertRaises(ValueError):self.text([(name,data)])
    def test_text_notice_tamper(self):
        self.payload['third-party/rust/demo-1.0.0/LICENSE']=b'other text'
        with self.assertRaises(ValueError):self.text()
    def test_text_embedded_archive_with_matching_index(self):
        data=b'license\nPK\x03\x04'+b'\x00'
        self.payload['third-party/rust/demo-1.0.0/LICENSE']=data
        self.index['packages'][0]['notice_files'][0]['sha256']=sha(data)
        with self.assertRaises(ValueError):self.text()
    def test_text_unreviewed_dll(self):
        self.payload['relayhush-server.reviewed-dlls.txt']=b'ffmpeg.dll\n'
        with self.assertRaises(ValueError):self.text()
    def test_text_missing_notice(self):
        del self.payload['third-party/rust/demo-1.0.0/LICENSE']
        with self.assertRaises(ValueError):self.text()
    def test_text_unreviewed_package(self):
        self.index['packages'][0]['crate_checksum']='b'*64
        with self.assertRaises(ValueError):self.text()
    def test_text_missing_index(self):
        with zipfile_for(self.payload.items()) as z,self.assertRaises(ValueError):guard.verify_text(z,self.evidence,self.audit)
    def test_text_duplicate_index_path(self):
        self.index['packages'][0]['notice_files']*=2
        with self.assertRaises(ValueError):self.text()
    def test_text_notice_symlink(self):
        info=zipfile.ZipInfo('third-party/rust/demo-1.0.0/OTHER-LICENSE');info.create_system=3;info.external_attr=0o120777<<16
        with self.assertRaises(ValueError):self.text([(info,b'LICENSE')])

if __name__=='__main__':unittest.main()
