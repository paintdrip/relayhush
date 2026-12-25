from pathlib import Path
import tempfile
import unittest
import zipfile

import build_managed_manifest as manifests
import managed_e2e_fixtures as lab

class ManagedE2EFixtureTests(unittest.TestCase):
    def test_exact_workspace_bump_preserves_external_records_and_crlf(self):
        root=b'[workspace]\r\nmembers=[]\r\n[workspace.package]\r\nversion = "0.1.0-alpha.2"\r\n'
        lock=b'version = 4\r\n'+b''.join(b'\r\n[[package]]\r\nname = "'+name.encode()+b'"\r\nversion = "0.1.0-alpha.2"\r\n' for name in sorted(lab.LOCAL_PACKAGES))+b'\r\n[[package]]\r\nname = "external"\r\nversion = "0.1.0-alpha.2"\r\nsource = "registry+https://github.com/rust-lang/crates.io-index"\r\nchecksum = "pin"\r\n'
        changed_root,changed_lock=lab.bump_bytes(root,lock)
        self.assertIn(b'version = "0.1.0-alpha.3"\r\n',changed_root)
        self.assertEqual(changed_lock.count(b'0.1.0-alpha.3'),len(lab.LOCAL_PACKAGES))
        self.assertIn(b'name = "external"\r\nversion = "0.1.0-alpha.2"',changed_lock)
        self.assertEqual(changed_lock.replace(b'0.1.0-alpha.3',b'0.1.0-alpha.2'),lock)
        for bad in (lock.replace(b'name = "relayhush-manager"',b'name = "wrong-manager"'),lock.replace(b'name = "relayhush-manager"\r\nversion = "0.1.0-alpha.2"',b'name = "relayhush-manager"\r\nversion = "0.1.0-alpha.4"')):
            with self.assertRaises(ValueError):lab.bump_bytes(root,bad)
        with self.assertRaises(ValueError):lab.bump_bytes(changed_root,lock)
    def test_inventory_zip_and_cross_fixture_relations(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp);roots=[];zips=[]
            for i,version in enumerate(lab.VERSIONS):
                root=p/f'package-{i}';root.mkdir()
                for name in manifests.REQUIRED:
                    dest=root/name;dest.parent.mkdir(parents=True,exist_ok=True)
                    dest.write_bytes(b'old desktop' if name=='relayhush-desktop.exe' and i==0 else b'new desktop' if name=='relayhush-desktop.exe' else name.encode())
                manifests.write_manifest(root,version)
                archive=p/f'{i}.zip'
                with zipfile.ZipFile(archive,'w') as z:
                    for entry in root.rglob('*'):
                        if entry.is_file():z.write(entry,entry.relative_to(root).as_posix())
                roots.append(root);zips.append(archive)
            lab.verify_triplet(roots,zips)
            # Exact ZIP and package differ, even though its manifest is still valid.
            with zipfile.ZipFile(zips[1],'a') as z:z.writestr('unexpected.txt','not in manifest')
            with self.assertRaises(ValueError):lab.verify_triplet(roots,zips)
    def test_refuses_stable_manager_replacement_and_bad_fixture_delta(self):
        old={'version':lab.VERSIONS[0],'files':{'relayhush-desktop.exe':(1,'old'),'relayhush-manager.exe':(4,'manager'),'relayhush-server.exe':(4,'server')}}
        nxt={'version':lab.VERSIONS[1],'files':dict(old['files'], **{'relayhush-desktop.exe':(1,'next')})}
        bad={'version':lab.VERSIONS[2],'files':nxt['files'].copy()}
        lab.compare_packages([old,nxt,bad])
        replace={'version':lab.VERSIONS[1],'files':dict(nxt['files'], **{'relayhush-manager.exe':(4,'replacement')})}
        with self.assertRaises(ValueError):lab.compare_packages([old,replace,bad])
        wrong={'version':lab.VERSIONS[2],'files':dict(bad['files'], **{'relayhush-desktop.exe':(1,'other')})}
        with self.assertRaises(ValueError):lab.compare_packages([old,nxt,wrong])

if __name__=='__main__':unittest.main()
