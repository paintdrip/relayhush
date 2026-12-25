"""Deterministic policy-wrapper tests; do not mock cryptographic verification as proof."""
import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import unittest

SCRIPT = pathlib.Path(__file__).with_name('verify_release_provenance.sh').resolve()
COMMIT = 'a' * 40
ASSETS = ['relayhush-0.1.0-alpha.2-source.zip',
          'relayhush-0.1.0-alpha.2-windows-x64-text-preview.zip', 'SHA256SUMS.txt']
CERT = {'sourceRepositoryIdentifier': '1511597455',
        'sourceRepositoryOwnerIdentifier': '108071652', 'buildTrigger': 'push',
        'runnerEnvironment': 'github-hosted', 'sourceRepositoryVisibilityAtSigning': 'public'}


@unittest.skipUnless(os.name == 'posix' and shutil.which('bash') and shutil.which('jq'),
                     'POSIX bash and jq required for release-verifier policy fixtures')
class ProvenancePolicy(unittest.TestCase):
    def run_fixture(self, cert=None, timestamp='Tlog', *, gh_exit=0, commit=COMMIT, missing=False):
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp)
            bin_dir = root / 'bin'
            bin_dir.mkdir()
            assets = root / 'assets'
            assets.mkdir()
            for name in ASSETS[:-1] if missing else ASSETS:
                (assets / name).write_bytes(b'fixture only')
            mock = bin_dir / 'gh'
            mock.write_text('#!/bin/sh\nprintf "%s\\n" "$*" >> "$MOCK_LOG"\n'
                            'printf "%s\\n" "$MOCK_VERIFY_JSON"\nexit "$MOCK_EXIT"\n')
            mock.chmod(0o700)
            env = dict(os.environ, PATH=f'{bin_dir}:{os.environ["PATH"]}',
                       MOCK_LOG=str(root / 'args'), MOCK_EXIT=str(gh_exit),
                       MOCK_VERIFY_JSON=json.dumps([{'verificationResult': {
                           'signature': {'certificate': CERT if cert is None else cert},
                           'verifiedTimestamps': [{'type': timestamp}]}}]))
            result = subprocess.run(['bash', str(SCRIPT), str(assets), commit],
                                    env=env, capture_output=True, text=True, timeout=10)
            args = (root / 'args').read_text() if (root / 'args').exists() else ''
            return result, args

    def test_explicit_policy_and_all_three_subjects(self):
        result, args = self.run_fixture()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.count('PROVENANCE_VERIFIED'), 3)
        self.assertEqual(len(args.splitlines()), 3)
        for name in ASSETS:
            self.assertIn(name, args)
        for flag in ['--repo paintdrip/relayhush',
                     '--cert-identity https://github.com/paintdrip/relayhush/.github/workflows/ci.yml@refs/heads/main',
                     '--source-ref refs/heads/main', f'--source-digest {COMMIT}',
                     f'--signer-digest {COMMIT}', '--deny-self-hosted-runners',
                     '--predicate-type https://slsa.dev/provenance/v1',
                     '--cert-oidc-issuer https://token.actions.githubusercontent.com']:
            self.assertEqual(args.count(flag), 3)
        self.assertNotIn('--no-public-good', args)

    def test_each_identity_or_transparency_mismatch_is_rejected(self):
        for field in CERT:
            with self.subTest(field=field):
                result, _ = self.run_fixture(dict(CERT, **{field: 'wrong'}))
                self.assertNotEqual(result.returncode, 0)
        result, _ = self.run_fixture(timestamp='TimestampAuthority')
        self.assertNotEqual(result.returncode, 0)

    def test_missing_asset_invalid_commit_and_verifier_failure(self):
        for kwargs in [{'missing': True}, {'commit': '../wrong'}, {'gh_exit': 1}]:
            with self.subTest(kwargs=kwargs):
                result, _ = self.run_fixture(**kwargs)
                self.assertNotEqual(result.returncode, 0)


if __name__ == '__main__':
    unittest.main()
