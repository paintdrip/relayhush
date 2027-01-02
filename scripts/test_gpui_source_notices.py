"""Integrity, completeness and scope only; this deliberately cannot approve a release."""
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tarfile
import tempfile
import tomllib
import unittest

ROOT=Path(__file__).resolve().parents[1]
DIR=ROOT / 'tools' / 'native-notices'
REF=DIR/'gpui-referenced-notices'
FIXTURE=ROOT/'scripts'/'fixtures'/'gpui-ux-v020'
FIXTURE_SHA={
    'Cargo.lock':'757c3fc36d60c783c39eca19e9cd1cbd88e3888d987289ffeafbd1015ddd20db',
    'workspace.toml':'ad44778057cd5752a46feb67fe6b0a9993d8252ffbce8ef32a8df144e6a57146',
    'desktop.toml':'a64c7744e62f5e822097101af7ef249ca84f5f1644ae3c542ea703333c04a303',
}
PRODUCTS=('appaudio','core','desktop','media','platform','server','updater')

def historical_fixture(name):
    raw=(FIXTURE/name).read_bytes()
    if hashlib.sha256(raw).hexdigest()!=FIXTURE_SHA[name]:
        raise AssertionError('Changed historical GPUI source fixture: '+name)
    return raw

def version_only_model(old):
    # Derive the sole permitted *test* .1 input from independently fixed .0
    # bytes, never by rewriting the actual checkout under review.
    for name in PRODUCTS:
        anchor=f'[[package]]\nname = "relayhush-{name}"\nversion = "0.2.0"\n'.encode()
        if old.count(anchor)!=1:
            raise AssertionError('Historical workspace package anchor differs')
        old=old.replace(anchor,anchor.replace(b'0.2.0',b'0.2.1'),1)
    return old

spec=importlib.util.spec_from_file_location('gpui_source_delta',DIR/'gpui_source_delta.py')
source=importlib.util.module_from_spec(spec); spec.loader.exec_module(source)

class GpuiNotices(unittest.TestCase):
    def test_ci_colored_tree_cannot_change_reported_license(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'tree.txt'; f.write_text('toy v1.0.0|MIT\ntoy v1.0.0|MIT (*)\n')
            self.assertEqual(source.read_tree(f),{('toy','1.0.0'):'MIT'})
            f.write_text('toy v1.0.0|MIT \x1b[33m(*)\x1b[0m\n')
            with self.assertRaisesRegex(ValueError,'color never'):source.read_tree(f)
    def test_actual_windows_host_delta_registry_pins_and_counts(self):
        d=json.loads((DIR/'gpui-windows-host-difference.json').read_text(encoding='utf-8'))
        raw=historical_fixture('Cargo.lock')
        import sys
        sys.path.insert(0,str(DIR))
        try:
            from gpui_host_evidence import known_lock_pair
            historical=known_lock_pair(raw)
        finally:sys.path.remove(str(DIR))
        self.assertEqual(hashlib.sha256(historical).hexdigest(),d['git_lf_lock_sha256'])
        self.assertEqual(hashlib.sha256(historical.replace(b'\n',b'\r\n')).hexdigest(),d['then_host_crlf_lock_sha256'])
        registry={(p['name'],p['version']):p.get('checksum') for p in tomllib.loads(raw.decode())['package']}
        additions=d['host_only'];self.assertEqual(d['cross_count']+len(additions)-len(d['cross_only']),d['host_count'])
        self.assertEqual({a['name'] for a in additions},{'schannel','vswhom','vswhom-sys','winapi-util','winreg'})
        for a in additions:
            self.assertEqual(registry[(a['name'],a['version'])],a['registry_sha256'])
            self.assertTrue(a['packaged_notice_inputs'])
            for n in a['packaged_notice_inputs']:self.assertRegex(n['sha256'],r'^[a-f0-9]{64}$')
    def test_current_accessibility_edge_cannot_rebind_the_historical_windows_host(self):
        import sys
        sys.path.insert(0,str(DIR))
        try:
            from gpui_host_evidence import known_lock_pair,require_package_rows,project_gateway_lock
            raw=historical_fixture('Cargo.lock')
            base=known_lock_pair(raw)
            self.assertEqual(len(project_gateway_lock(raw))-len(base),len(b' "accesskit 0.24.1",\n'))
            for damaged in (raw.replace(b'"accesskit 0.24.1"',b'"accesskit 0.24.2"',1),raw+b'\n',base):
                with self.assertRaises(ValueError):known_lock_pair(damaged)
            for rows in ([],[{'name':'fake','version':'1','declared_license':'MIT','registry_sha256':None}]*430):
                with self.assertRaises(ValueError):require_package_rows(rows)
        finally:sys.path.remove(str(DIR))

    def test_provider_selection_reconstructs_only_the_exact_gateway_lock(self):
        import sys
        sys.path.insert(0,str(DIR))
        try:
            from gpui_host_evidence import known_lock_pair,GATEWAY_LF,project_ux_desktop_edges
            raw=project_ux_desktop_edges(historical_fixture('Cargo.lock'))
            edge=b' "relayhush-updater",\n "rustls",\n'
            before=raw.replace(edge,b' "relayhush-updater",\n',1)
            self.assertEqual(hashlib.sha256(before).hexdigest(),GATEWAY_LF)
            self.assertEqual(known_lock_pair(before),known_lock_pair(raw))
            for bad in (edge+edge,edge.replace(b'rustls',b'ring')):
                with self.assertRaises(ValueError):known_lock_pair(raw.replace(edge,bad,1))
        finally:sys.path.remove(str(DIR))

    def test_new_direct_edges_project_only_the_exact_build2_lock(self):
        import sys
        sys.path.insert(0,str(DIR))
        try:
            from gpui_host_evidence import known_lock_pair,project_ux_desktop_edges,VOICE_TLS_LF
            raw=historical_fixture('Cargo.lock')
            previous=project_ux_desktop_edges(raw)
            self.assertEqual(hashlib.sha256(previous).hexdigest(),VOICE_TLS_LF)
            self.assertEqual(known_lock_pair(previous),known_lock_pair(raw))
            desktop=b'[[package]]\nname = "relayhush-desktop"\nversion = "0.2.0"\ndependencies = [\n'
            self.assertEqual(raw.count(desktop),1)
            anchor=desktop+b' "accesskit 0.24.1",\n "arboard",\n'
            for damaged in (raw.replace(anchor,anchor+b' "arboard",\n',1),
                            raw.replace(b' "arboard",\n',b' "arboard 9.9.9",\n',1),
                            raw.replace(b'5431821880927e54cba8ee9780c01a498b96e7ae3e8fc9916bdd85c073c1e8cb',b'0'*64,1),
                            raw+b'\n'):
                with self.assertRaises(ValueError):known_lock_pair(damaged)
        finally:sys.path.remove(str(DIR))

    def test_new_direct_manifest_and_actual_focus_features_refuse_tampering(self):
        import sys
        sys.path.insert(0,str(DIR))
        try:
            from gpui_host_evidence import require_ux_manifest,require_ux_manifest_checkout,require_ux_focus_features,UX_FOCUS_FEATURES
            manifest=historical_fixture('desktop.toml').decode('utf-8')
            require_ux_manifest(manifest)
            lf=manifest.encode('utf-8')
            require_ux_manifest_checkout(lf,lf)
            require_ux_manifest_checkout(lf.replace(b'\n',b'\r\n'),lf)
            for edited in (lf.replace(b'\n',b'\r\n',1),lf+b'\n',lf.replace(b'"clock"',b'"serde"',1)):
                with self.assertRaises(ValueError):require_ux_manifest_checkout(edited,lf)
            for bad in (manifest.replace('features = ["clock"]','features = ["clock", "serde"]',1),
                        manifest.replace('features = ["image-data"]','features = ["image-data", "wayland-data-control"]',1),
                        manifest.replace('"dep:arboard"','"arboard/wayland-data-control"',1),
                        manifest.replace('version = "=3.7.0"','version = "=3.7.1"',1)):
                self.assertNotEqual(bad,manifest)
                with self.assertRaises(ValueError):require_ux_manifest(bad)
            with tempfile.TemporaryDirectory() as d:
                graph=Path(d)/'features.txt'
                good=''.join(f'{name} v{version}|MIT OR Apache-2.0|{",".join(features)}\n' for (name,version),features in UX_FOCUS_FEATURES.items())
                graph.write_text(good)
                require_ux_focus_features(graph)
                for bad in (good.replace('image-data','image-data,wayland-data-control'),
                            good.replace('clock,','',1),good.replace('MIT OR Apache-2.0','MIT',1),
                            good.replace('arboard v3.7.0','arboard v3.7.1'),good.splitlines()[1]+'\n',
                            good+'arboard v3.7.0|MIT OR Apache-2.0|image-data\n'):
                    graph.write_text(bad)
                    with self.assertRaises(ValueError):require_ux_focus_features(graph)
        finally:sys.path.remove(str(DIR))

    def test_legacy_chrono_scope_rejects_unconditional_alias_and_extra_selectors(self):
        import sys
        sys.path.insert(0,str(DIR))
        try:
            from gpui_host_evidence import require_ux_manifest
            manifest=(ROOT/'crates/desktop/Cargo.toml').read_text(encoding='utf-8')
            self.assertIn('features = ["clock"], optional = true',manifest)
            self.assertIn('"dep:chrono"',manifest)
            require_ux_manifest(manifest)
            for bad in (manifest.replace('features = ["clock"], optional = true','features = ["clock"]',1),
                        manifest.replace('"dep:chrono", ','',1),
                        manifest.replace('"dep:chrono"','"chrono/clock"',1),
                        manifest.replace('portable-provenance = [','portable-provenance = ["dep:chrono", ',1),
                        manifest.replace('portable-provenance = [','portable-provenance = ["chrono?/clock", ',1),
                        manifest.replace('"dep:chrono"','"dep:chrono", "dep:chrono"',1),
                        manifest.replace('default = ["gpui-shell"]','default = []',1),
                        manifest.replace('stable-client = ["gpui-shell", ','stable-client = [',1),
                        manifest.replace('[dependencies]','[dependencies]\ncalendar = { package = "chrono", version = "=0.4.46", optional = true }',1)):
                self.assertNotEqual(bad,manifest)
                with self.assertRaises(ValueError):require_ux_manifest(bad)
        finally:sys.path.remove(str(DIR))

    def test_legacy_chrono_absence_graph_is_not_an_empty_or_partial_graph(self):
        import sys
        sys.path.insert(0,str(DIR))
        try:
            from gpui_host_evidence import require_legacy_chrono_absent
            with tempfile.TemporaryDirectory() as d:
                graph=Path(d)/'legacy.txt'
                good=''.join(f'{name} v0.2.0|MIT\n' for name in
                             ('relayhush-desktop','relayhush-server','relayhush-updater','relayhush-platform'))
                graph.write_text(good+'\nsnap v1.1.1|BSD-3-Clause\n')
                self.assertEqual(require_legacy_chrono_absent(graph,portable=True),5)
                graph.write_text(good)
                self.assertEqual(require_legacy_chrono_absent(graph,portable=False),4)
                for bad,portable in ((good+'chrono v0.4.46|MIT OR Apache-2.0\n',False),
                                     (good,True),('',False),('relayhush-desktop v0.2.0|MIT\n',False),
                                     (good+'snap v1.1.1|BSD-3-Clause\n',False)):
                    graph.write_text(bad)
                    with self.assertRaises(ValueError):require_legacy_chrono_absent(graph,portable=portable)
        finally:sys.path.remove(str(DIR))

    def test_current_version_scope_never_rebinds_historical_review(self):
        import sys
        sys.path.insert(0,str(DIR))
        try:
            from gpui_host_evidence import known_lock_pair,require_ux_manifest_checkout,UX_DIRECT_LF
            old=historical_fixture('Cargo.lock')
            self.assertEqual(hashlib.sha256(old).hexdigest(),UX_DIRECT_LF)
            workspace=historical_fixture('workspace.toml')
            desktop=historical_fixture('desktop.toml')
            current=(ROOT/'Cargo.lock').read_bytes().replace(b'\r\n',b'\n')
            actual=(ROOT/'Cargo.toml').read_bytes().replace(b'\r\n',b'\n')
            version=tomllib.loads(actual.decode('utf-8'))['workspace']['package']['version']
            self.assertIn(version,('0.2.0','0.2.1'))
            modeled=version_only_model(old)
            anchor=b'[workspace.package]\nversion = "0.2.0"'
            self.assertEqual(workspace.count(anchor),1)
            if version=='0.2.0':
                self.assertEqual(actual,workspace)
                self.assertEqual(current,old)
                self.assertEqual(known_lock_pair(current),known_lock_pair(old))
            else:
                self.assertEqual(actual,workspace.replace(anchor,anchor.replace(b'0.2.0',b'0.2.1'),1))
                self.assertEqual(current,modeled)
                with self.assertRaises(ValueError):known_lock_pair(current)
            # Even the exact version-only candidate is not historically approved.
            for bad in (modeled,modeled+b'\n',
                        modeled.replace(b'"arboard",',b'"arboard 9.9.9",',1),
                        modeled.replace(b'5431821880927e54cba8ee9780c01a498b96e7ae3e8fc9916bdd85c073c1e8cb',b'0'*64,1)):
                with self.assertRaises(ValueError):known_lock_pair(bad)
            require_ux_manifest_checkout((ROOT/'crates/desktop/Cargo.toml').read_bytes(),desktop)
        finally:sys.path.remove(str(DIR))

    def test_exact_immutable_sources_and_packaged_inputs(self):
        src=json.loads((DIR/'gpui-source-delta.json').read_text(encoding='utf-8'))
        all_locked={(x['name'],x['version']):x for x in tomllib.loads((ROOT/'Cargo.lock').read_text(encoding='utf-8'))['package']}
        added=src['new_registry_sources']; keys=[(x['name'],x['version']) for x in added]
        self.assertEqual(len(keys),len(set(keys)))
        self.assertIn('not a linked-binary',src['scope'])
        self.assertEqual(len(added)-len(src['removed_by_name_version']),src['gpui_packages']-src['legacy_packages'])
        for item,key in zip(added,keys):
            locked=all_locked[key];self.assertEqual(locked['checksum'],item['registry_sha256'])
            inputs=item['packaged_notice_inputs'];self.assertEqual(len(inputs),len({i['path'] for i in inputs}))
            for i in inputs:
                self.assertRegex(i['sha256'],r'^[0-9a-f]{64}$')
                self.assertFalse(Path(i['path']).is_absolute());self.assertNotIn('..',Path(i['path']).parts)
        gap={(r['name'],r['version']) for r in added if not r['packaged_notice_inputs']}
        ref=json.loads((REF/'reference.json').read_text(encoding='utf-8')); self.assertIn('not a component',ref['scope'])
        self.assertEqual({(r['crate'],r['version']) for r in ref['crates']},gap)
        claimed=set()
        for r in ref['crates']:
            sha=r['archive_vcs_commit'];self.assertRegex(sha,r'^[0-9a-f]{40}$')
            for n in r['sources']:
                self.assertIn('/'+sha+'/',n['url'])
                self.assertTrue(n['url'].startswith('https://raw.githubusercontent.com/'))
                self.assertEqual(n['url'],r['repository'].replace('https://github.com/','https://raw.githubusercontent.com/')+'/'+sha+'/'+n['path'])
                h=n['sha256'];f=REF/(h+'.txt');self.assertFalse(f.is_symlink())
                self.assertEqual(h,hashlib.sha256(f.read_bytes()).hexdigest());claimed.add(f.name)
        self.assertEqual(claimed,{p.name for p in REF.glob('*.txt')})
    def test_archive_rejects_modified_and_unexpected_member(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'toy-1.0.0.crate'
            def pack(name):
                with tarfile.open(p,'w:gz') as f:
                    data=b'fixture notice';i=tarfile.TarInfo(name);i.size=len(data);f.addfile(i,io.BytesIO(data))
                return hashlib.sha256(p.read_bytes()).hexdigest()
            digest=pack('toy-1.0.0/LICENSE')
            self.assertEqual(source.archive_inventory(p.parent,'toy','1.0.0',digest)[0]['sha256'],hashlib.sha256(b'fixture notice').hexdigest())
            with self.assertRaisesRegex(ValueError,'hash mismatch'):source.archive_inventory(p.parent,'toy','1.0.0','0'*64)
            for name in ['toy-1.0.0/../LICENSE','not-this-crate/LICENSE','toy-1.0.0//LICENSE','toy-1.0.0/src//LICENSE','toy-1.0.0/src/./LICENSE','toy-1.0.0/C:/LICENSE',r'toy-1.0.0/src\LICENSE']:
                digest=pack(name)
                with self.assertRaisesRegex(ValueError,'member path'):source.archive_inventory(p.parent,'toy','1.0.0',digest)
