"""A passive checkout audit must never authorize distribution."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import tomllib
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / 'scripts/stable_version_contract_audit.py'
MEMBERS = ('core', 'desktop', 'server', 'platform', 'media', 'appaudio', 'updater', 'relayhush-enum-compat')


class StableVersionContract(unittest.TestCase):
    def invoke(self, root, version='0.2.1'):
        run = subprocess.run([sys.executable, '-B', str(SCRIPT), '--repo', str(root),
                              '--version', version], capture_output=True, text=True)
        self.assertIn(run.returncode, (0, 1, 2), run.stderr)
        self.assertTrue(run.stdout, run.stderr)
        data = json.loads(run.stdout)
        self.assertIs(data['distribution_authorized'], False)
        return run.returncode, data

    def coherent_fixture(self, root, version='0.2.1'):
        # Persist an inert historical contract shape in this test, rather than
        # deriving a nominally old fixture from an evolving actual checkout.
        ms = ', '.join(f'"crates/{m}"' for m in MEMBERS)
        names = [f'relayhush-{version}-windows-x64-client.{ext}' for ext in ('msi','zip')]
        msi, portable = names
        contents = {
            'Cargo.toml': f'[workspace]\nmembers = [{ms}]\n[workspace.package]\nversion = "{version}"\n',
            'Cargo.lock': '\n'.join(f'[[package]]\nname = "relayhush-{m}"\nversion = "{version}"\n'
                                    for m in MEMBERS if m != 'relayhush-enum-compat') +
                          '\n[[package]]\nname = "from_variants"\nversion = "1.0.2"\n',
            'scripts/final_native_candidate.py': f"FINAL_VERSION='{version}'\n",
            'scripts/build_verified_member_packages.py': (
                f"PUBLIC_FILES={{{', '.join(repr(n) for n in names)}}}\n"
                "def fixture(rec, module, stage, export, work):\n"
                f"    assert rec['product_version']=='{version}'\n"
                f"    lock = {{'product_version':'{version}'}}\n"
                f"    module._validate_locked_native_paths(stage,1,2,3,4,'{version}')\n"
                f"    msi=export/'{msi}'; portable=export/'{portable}'\n"
                f"    module.render_wix(work, [],'{version}','native')\n"),
            'scripts/final_native_review_rendezvous.py': (
                f"def fixture(identity):\n    assert identity['product_version']=='{version}'\n"),
            'scripts/restricted_member_transfer.py': f"ASSETS={{{', '.join(repr(n) for n in names)}}}\n",
            '.github/workflows/native-media-final.yml': (
                "          name: native-member-restricted-age-ciphertext\n          path: |\n" +
                ''.join('            ${{ steps.artifact-root.outputs.root }}/member-restricted-transfer/' + n + '\n'
                        for n in (msi + '.age', portable + '.age', 'transfer-manifest.json')) +
                "          retention-days: 1\n"),
            'tools/windows-installer/package.py': (
                "def fixture(lock, product_version, versions, major, minor, build, version):\n"
                "    assert lock['product_version'] == product_version\n"
                "    assert versions.get('relayhush-desktop') == versions.get('relayhush-server') == product_version\n"
                "    assert major <= 255 and minor <= 255 and build <= 65535\n"
                "    add(Language='1033', Version=version,)\n"),
            'crates/desktop/src/update_ui.rs': (
                'const CURRENT_VERSION: &str = env!("CARGO_PKG_VERSION");\n'
                'check_for_update_cancellable(CURRENT_VERSION, flavor, flavor.channel(), cancel)\n'),
            'crates/updater/src/lib.rs': (
                "r.tag_name.strip_prefix('v')\nVersion::parse(raw)\n"
                "Channel::Stable => v.pre.is_empty() && v.build.is_empty()\n"
                "v <= current || v.to_string() != raw\n"
                'format!("relayhush-{version}-windows-x64-client.msi")\n'
                'let name = flavor.asset_name(&v);\nstable_msi::verify(path, offer.version())\n'),
            'crates/updater/src/stable_msi.rs': (
                'fn verify(path: &Path, expected: &str)\n("ProductVersion", expected)\n'
                'property(&db, key)?.as_deref() != Some(value)\n'),
        }
        for m in MEMBERS:
            product = m != 'relayhush-enum-compat'
            name = 'relayhush-' + m if product else 'from_variants'
            inheritance = 'version.workspace = true' if product else 'version = "1.0.2"'
            contents[f'crates/{m}/Cargo.toml'] = f'[package]\nname = "{name}"\n{inheritance}\n'
        for name, value in contents.items():
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(value)

    def test_actual_checkout_distinguishes_current_product_from_requested(self):
        actual = tomllib.loads((ROOT / 'Cargo.toml').read_text())['workspace']['package']['version']
        other = '0.2.1' if actual != '0.2.1' else '0.2.2'
        code, result = self.invoke(ROOT, other)
        self.assertEqual(code, 1)
        workspace = next(m for m in result['mismatches'] if m['field'] == 'workspace.version')
        self.assertEqual(workspace['observed'], actual)
        self.assertEqual(workspace['expected'], other)
        self.assertEqual(result['verdict'], 'version-mismatch, not distribution authorization')

    def test_persisted_historical_fixture_exposes_real_scope_of_version_mismatch(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.coherent_fixture(root, '0.2.0')
            code, result = self.invoke(root)
            self.assertEqual(code, 1)
            fields = {m['field'] for m in result['mismatches']}
            self.assertEqual(len(fields), 25)
            self.assertTrue({'workspace.version', 'lock.relayhush-desktop',
                             'FINAL_VERSION', 'PUBLIC_FILES', 'ciphertext.assets',
                             'review.product_version', 'transfer.ASSETS'} <= fields)

    def test_coherent_fixture_never_authorizes_distribution(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.coherent_fixture(root)
            code, result = self.invoke(root)
            self.assertEqual(code, 0, result)
            self.assertEqual(result['mismatches'], [])
            self.assertEqual(result['verdict'], 'version-consistent, not distribution authorization')

    def test_mixed_assets_and_installer_call_fail(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.coherent_fixture(root)
            f = root / 'scripts/build_verified_member_packages.py'
            f.write_text(f.read_text().replace('0.2.1-windows-x64-client.zip', '0.2.0-windows-x64-client.zip', 1)
                         .replace("'0.2.1','native'", "'0.2.0','native'"))
            code, result = self.invoke(root)
            self.assertEqual(code, 1)
            fields = {m['field'] for m in result['mismatches']}
            self.assertTrue({'PUBLIC_FILES', 'installer.render_wix.version'} <= fields, result)

    def test_incomplete_or_dynamic_contract_is_not_consistent(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.coherent_fixture(root)
            f = root / 'scripts/final_native_candidate.py'
            f.write_text(f.read_text().replace("FINAL_VERSION='0.2.1'", "FINAL_VERSION=compute()"))
            code, result = self.invoke(root)
            self.assertEqual(code, 1)
            self.assertIn('FINAL_VERSION', {m['field'] for m in result['mismatches']})

    def test_missing_ciphertext_and_comment_only_updater_are_unrecognized(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.coherent_fixture(root)
            f = root / '.github/workflows/native-media-final.yml'
            f.write_text(f.read_text().replace('relayhush-0.2.1-windows-x64-client.zip.age', 'wrong.zip.age'))
            f = root / 'crates/desktop/src/update_ui.rs'
            f.write_text(f.read_text().replace('const CURRENT_VERSION: &str = env!("CARGO_PKG_VERSION");',
                                               '// const CURRENT_VERSION: &str = env!("CARGO_PKG_VERSION");'))
            code, result = self.invoke(root)
            self.assertEqual(code, 1)
            fields = {m['field'] for m in result['mismatches']}
            self.assertTrue({'ciphertext.assets', 'updater.current_workspace_version'} <= fields)

    def test_numeric_msi_bounds_and_four_part_versions_rejected(self):
        for version in ('0.2.0.2', '0.2.1-beta', '256.0.0', '1.0.65536'):
            with self.subTest(version=version):
                code, result = self.invoke(ROOT, version)
                self.assertEqual(code, 2)
                self.assertEqual(result['verdict'], 'invalid stable version, not distribution authorization')


if __name__ == '__main__':
    unittest.main()
