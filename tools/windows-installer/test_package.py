import hashlib
from pathlib import Path
import tempfile
import unittest
import xml.etree.ElementTree as ET

import package

NS = {'w': 'http://schemas.microsoft.com/wix/2006/wi'}

class PackageTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        self.payload = self.root / 'payload'
        self.payload.mkdir()
        self.files = {'relayhush-lifecycle.exe': b'fixture', 'LICENSE.txt': b'fixture license'}
        for name, data in self.files.items():
            (self.payload / name).write_bytes(data)
        self.manifest = {name: {'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()} for name, data in self.files.items()}

    def test_exact_payload_and_no_path_escape(self):
        self.assertEqual(package.validate_payload(self.payload, self.manifest), sorted(self.files))
        (self.payload / 'unknown.exe').write_bytes(b'extra')
        with self.assertRaises(ValueError):
            package.validate_payload(self.payload, self.manifest)
        (self.payload / 'unknown.exe').unlink()
        (self.payload / 'LICENSE.txt').write_bytes(b'tampered')
        with self.assertRaises(ValueError):
            package.validate_payload(self.payload, self.manifest)
        for name in ('../escape', 'C:/evil', 'nul.txt', 'x/file:stream', 'X./file', 'foo\\bar'):
            with self.assertRaises(ValueError):
                package.safe_path(name)

    def test_case_collisions_and_unknown_executable(self):
        with self.assertRaises(ValueError):
            package.validate_payload(self.payload, dict(self.manifest, **{'license.TXT': self.manifest['LICENSE.txt']}))
        with self.assertRaises(ValueError):
            package.fixture_paths(['relayhush-lifecycle.exe', 'LICENSE.txt', 'other.exe'])

    def test_fixture_uses_standard_per_user_install(self):
        root = ET.fromstring(package.render_wix(self.payload, sorted(self.files), '1.0.1', 'fixture'))
        prod = root.find('w:Product', NS)
        self.assertEqual(prod.attrib['Name'], 'Relayhush Installer Lifecycle Fixture')
        self.assertEqual(prod.find('w:Package', NS).attrib['InstallScope'], 'perUser')
        self.assertEqual(prod.find('w:Package', NS).attrib['InstallPrivileges'], 'limited')
        self.assertIsNotNone(prod.find('.//w:Directory[@Id="LocalAppDataFolder"]/w:Directory[@Id="installFolder"]', NS)) # no installer-owned shared Programs parent
        shortcut = prod.find('.//w:Shortcut', NS)
        self.assertEqual(shortcut.attrib['Target'], '[#clientexe]')
        self.assertEqual(prod.find('w:CustomAction', NS).attrib['FileKey'], 'clientexe')
        self.assertFalse(prod.findall('.//w:ServiceInstall', NS))
        self.assertIn('ARPNOMODIFY', [p.attrib['Id'] for p in prod.findall('w:Property', NS)]) # first-party authored
        self.assertFalse(prod.findall('.//w:RemoveFile', NS))
        self.assertEqual(prod.find('w:MajorUpgrade', NS).attrib['Schedule'], 'afterInstallInitialize')

    def test_release_ui_is_first_party_and_uses_standard_dialogs(self):
        root = ET.fromstring(package.render_wix(self.payload, ['relayhush-desktop.exe'], '0.2.0', 'native'))
        prod = root.find('w:Product', NS)
        self.assertFalse(prod.findall('w:UIRef', NS))
        self.assertFalse(prod.findall('.//w:Binary', NS))
        self.assertFalse(prod.findall('.//w:WixVariable', NS))
        props = {p.attrib['Id']:p.attrib['Value'] for p in prod.findall('w:Property', NS)}
        self.assertEqual(props['ARPNOMODIFY'], '1')
        self.assertNotIn('MEMBER_LAUNCH', props) # unchecked by default
        ui = prod.find('w:UI', NS)
        dialogs = {d.attrib['Id']:d for d in ui.findall('w:Dialog', NS)}
        self.assertTrue({'MemberWelcome','MemberProgress','MemberFinish','MemberCancel','MemberFatal','MemberCancelled','MemberError','FilesInUse'} <= dialogs.keys())
        self.assertEqual(dialogs['MemberProgress'].attrib['Modeless'],'yes')
        actions = prod.findall('.//w:CustomAction', NS)
        self.assertEqual([a.attrib['Id'] for a in actions], ['LaunchClient'])
        launch = ui.findall('.//w:Publish[@Value="LaunchClient"]', NS)
        self.assertEqual(len(launch), 1)
        self.assertEqual(launch[0].text, 'MEMBER_LAUNCH = 1 AND NOT Installed')
        self.assertEqual(ui.find('w:Dialog[@Id="MemberFinish"]/w:Control[@Id="Finish"]/w:Publish[@Value="LaunchClient"]', NS), launch[0])
        self.assertIsNotNone(ui.find('w:InstallUISequence/w:Show[@Dialog="MemberFinish"][@OnExit="success"]', NS))
        self.assertFalse(prod.findall('.//w:Custom[@Action="LaunchClient"]', NS))
        for table in ('InstallUISequence','AdminUISequence'):
            self.assertEqual({row.attrib['OnExit'] for row in ui.findall(f'w:{table}/w:Show', NS) if 'OnExit' in row.attrib}, {'success','cancel','error'})
        self.assertEqual({c.attrib['Id'] for c in dialogs['MemberError'].findall('w:Control', NS)}, {'ErrorText','A','C','I','N','O','R','Y'})
        self.assertEqual({e.attrib['Value'] for e in dialogs['FilesInUse'].findall('.//w:Publish', NS)}, {'Ignore','Retry','Exit'})
        self.assertNotIn('WixUI', ET.tostring(prod, encoding='unicode'))

    def test_native_install_affirmatively_agrees_before_execute_and_fixture_unchanged(self):
        root=ET.fromstring(package.render_wix(self.payload,['relayhush-desktop.exe'],'0.2.0','native'))
        prod=root.find('w:Product',NS)
        prop=prod.find('w:Property[@Id="MEMBER_BINARY_TERMS"]',NS)
        self.assertIsNotNone(prop,'no explicit native assent property')
        self.assertEqual(prop.attrib['Secure'],'yes')
        self.assertNotEqual(prop.attrib.get('Value'),'1')
        self.assertIn('Installed OR MEMBER_BINARY_TERMS = "1"',{c.text for c in prod.findall('w:Condition',NS)})
        self.assertIsNotNone(prod.find('w:InstallUISequence/w:LaunchConditions[@Suppress="yes"]',NS))
        self.assertIsNotNone(prod.find('w:InstallExecuteSequence/w:LaunchConditions',NS))
        btn=prod.find('.//w:Dialog[@Id="MemberWelcome"]/w:Control[@Id="Install"]',NS)
        self.assertEqual(btn.attrib['Text'],'Agree & Install')
        self.assertIsNone(btn.attrib.get('Default'),'no acceptance by default')
        agree=btn.find('w:Publish[@Property="MEMBER_BINARY_TERMS"]',NS)
        finish=btn.find('w:Publish[@Event="EndDialog"]',NS)
        self.assertEqual((agree.attrib['Value'],agree.attrib['Order'],finish.attrib['Order']),('1','1','2'))
        body=prod.find('.//w:Dialog[@Id="MemberWelcome"]/w:Control[@Id="Detail"]',NS).attrib['Text']
        self.assertIn('2026-12-30/1',body)
        self.assertIn('MIT',body)
        fixture=ET.fromstring(package.render_wix(self.payload,sorted(self.files),'1.0.1','fixture'))
        self.assertIsNone(fixture.find('.//w:Property[@Id="MEMBER_BINARY_TERMS"]',NS))
        self.assertNotIn('Installed OR MEMBER_BINARY_TERMS = "1"',{c.text for c in fixture.findall('.//w:Condition',NS)})

    def test_normal_numbered_native_version_is_supported(self):
        root = ET.fromstring(package.render_wix(self.payload, ['relayhush-desktop.exe'], '0.2.0', 'native'))
        product = root.find('w:Product', NS)
        self.assertEqual(product.attrib['Version'], '0.2.0')
        self.assertEqual(product.attrib['UpgradeCode'], package.IDENTITIES['native'][2])
        self.assertNotEqual(product.attrib['UpgradeCode'], package.IDENTITIES['fixture'][2])
        with self.assertRaises(ValueError):
            package.render_wix(self.payload, ['relayhush-desktop.exe'], '0.2.0-alpha.1', 'native')

    def test_native_add_remove_programs_uses_artwork_not_a_binary(self):
        names = [package.IDENTITIES['native'][1]]
        product = ET.fromstring(package.render_wix(self.payload,names,'0.2.1','native')).find('w:Product',NS)
        icon = product.find('w:Icon',NS)
        self.assertEqual(Path(icon.attrib['SourceFile']).read_bytes()[:6], bytes([0,0,1,0,15,0]))
        self.assertEqual(product.find('w:Property[@Id="ARPPRODUCTICON"]',NS).attrib['Value'], icon.attrib['Id'])
        self.assertEqual(product.find('.//w:Shortcut',NS).attrib['Target'], '[#clientexe]')

    def test_intentional_failure_is_only_available_to_fixture(self):
        root = ET.fromstring(package.render_wix(self.payload, sorted(self.files), '0.2.1', 'fixture', fail_upgrade=True))
        product = root.find('w:Product', NS)
        self.assertIsNotNone(product.find('w:CustomAction[@Id="FixtureAbort"]', NS))
        self.assertEqual(product.find('w:InstallExecuteSequence/w:Custom[@Action="FixtureAbort"]', NS).attrib['After'], 'InstallFiles')
        with self.assertRaises(ValueError):
            package.render_wix(self.payload, ['relayhush-desktop.exe'], '0.2.1', 'native', fail_upgrade=True)

    def test_derived_marker_and_manifest_are_flavor_exact(self):
        for flavor in ('msi','portable'):
            dest = self.root / flavor
            names = package.derive_payload(self.payload, sorted(self.files), self.manifest, dest, 'fixture', flavor)
            self.assertEqual((dest/'relayhush-installation.txt').read_bytes(), ('relayhush-windows-x64-'+flavor+'-v1\n').encode('ascii'))
            manifest = package.read_json(dest/'PACKAGE-MANIFEST.json')
            self.assertEqual(set(manifest['files']), set(names)-{'PACKAGE-MANIFEST.json'})
            self.assertEqual(manifest['files']['relayhush-lifecycle.exe'], self.manifest['relayhush-lifecycle.exe'])
            if flavor == 'portable':
                archive = self.root / 'fixture.zip'
                package.write_portable(dest,names,archive)
                with package.zipfile.ZipFile(archive) as handle:
                    self.assertEqual(sorted(handle.namelist()), names)
                    self.assertEqual(handle.read('relayhush-installation.txt'), b'relayhush-windows-x64-portable-v1\n')
        with self.assertRaises(ValueError):
            package.derive_payload(self.payload, sorted(self.files), self.manifest, self.root/'msi', 'fixture', 'msi')

    def test_native_fails_closed_without_checked_in_approval(self):
        with self.assertRaisesRegex(ValueError, 'independent review'):
            package.native_paths(self.payload, self.root / 'candidate-inventory.json')

if __name__ == '__main__':
    unittest.main()
