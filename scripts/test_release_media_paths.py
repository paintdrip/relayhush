"""Public alpha publication must depend on both actual authenticated call paths."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WF = ROOT / '.github' / 'workflows'


class AuthenticatedCallPublication(unittest.TestCase):
    def test_legacy_alpha_does_not_publish_when_numbered_release_is_pending(self):
        main = (WF / 'ci.yml').read_text(encoding='utf-8')
        release = main.split('  publish-alpha:', 1)[1]
        self.assertRegex(release, r"(?m)^    if: false && ")
        self.assertNotIn('releases/download/v0.1.0-alpha.3/', (ROOT/'README.md').read_text(encoding='utf-8'))

    def test_main_source_merge_keeps_text_checks_without_uploading_binary(self):
        main=(WF/'ci.yml').read_text(encoding='utf-8')
        text_job=main.split('  windows-text-preview:',1)[1].split('  verify-real-media:',1)[0]
        self.assertIn('collect_portable_provenance_notices.py',text_job)
        self.assertIn('release_archive_guard.py text',text_job)
        uploader=text_job.split('uses: actions/upload-artifact@v4',1)[1].split('with:',1)[0]
        self.assertIn("github.ref == 'refs/heads/portable-publisher-adoption-20261228'",uploader)
        self.assertNotIn("refs/heads/main",uploader)
        self.assertIn("if: false &&",main.split('  publish-alpha:',1)[1].split('needs:',1)[0])

    def test_release_depends_on_actual_user_call_paths(self):
        main = (WF / 'ci.yml').read_text(encoding='utf-8')
        publish = main.split('  publish-alpha:', 1)[1]
        needs = re.search(r'^    needs: \[([^\]]+)\]', publish, re.M).group(1).split(', ')
        for gate, path in [('verify-authorized-group', 'authorized-two-peer-media-lab.yml'),
                           ('verify-personal-relay', 'dm-peer-media-lab.yml'),
                           ('verify-global-hotkeys', 'native-hotkeys-lab.yml'),
                           ('verify-local-control-audio', 'local-cues-pulse.yml')]:
            with self.subTest(gate=gate):
                self.assertIn(gate, needs)
                self.assertRegex(main, rf'(?m)^  {gate}:\n    if: [^\n]*refs/heads/main[^\n]*\n    uses: \./\.github/workflows/{re.escape(path)}$')
                flow = (WF / path).read_text(encoding='utf-8')
                self.assertRegex(flow, r'(?m)^  workflow_call:$')
                self.assertNotIn('actions/upload-artifact', flow)

    def test_release_verifies_actual_appearance_restart_without_shipping_ui_evidence_as_an_executable(self):
        main=(WF/'ci.yml').read_text(encoding='utf-8')
        release=main.split('  publish-alpha:',1)[1]
        self.assertIn('verify-native-appearance', re.search(r'^    needs: \[([^\]]+)\]', release, re.M).group(1).split(', '))
        self.assertIn('uses: ./.github/workflows/gpui-workbench.yml', main)
        lab=(WF/'gpui-workbench.yml').read_text(encoding='utf-8')
        self.assertRegex(lab,r'(?m)^  workflow_call:$')
        self.assertIn('smoke_gpui_window.py',lab)
        self.assertIn('smoke_gpui_windows.ps1',lab)
        self.assertIn('gpui-screens/conversation.png',lab)
        for prefix in lab.split('uses: actions/upload-artifact@')[:-1]:
            self.assertIn("github.event_name != 'push'",prefix.rsplit('if:',1)[-1])
        self.assertNotIn('path: target/',lab)
        legacy=(WF/'desktop-ux-lab.yml').read_text(encoding='utf-8')
        self.assertIn('path: ux-captures/*.png',legacy)

    def test_primary_avatar_checks_use_real_gpui_and_keep_server_and_legacy_evidence(self):
        main=(WF/'ci.yml').read_text(encoding='utf-8')
        self.assertIn('uses: ./.github/workflows/private-avatars-lab.yml',main)
        self.assertIn('uses: ./.github/workflows/gpui-voice-lab.yml',main)
        gpui=(WF/'gpui-voice-lab.yml').read_text(encoding='utf-8')
        self.assertIn('GUI_SCENARIO: avatars',gpui)
        private=(WF/'private-avatars-lab.yml').read_text(encoding='utf-8')
        legacy=private.split('  native-avatar-ui:',1)[1].split('  windows-text-scope:',1)[0]
        self.assertIn("github.ref == 'refs/heads/desktop-private-avatars-20261228'",legacy)
        self.assertIn('smoke_avatar_ux.py',legacy)
        self.assertIn('cargo test -p relayhush-server --test avatar_api --locked',private)

    def test_windows_helper_runs_the_release_source_export_not_the_checkout(self):
        flow = (WF / 'media-assisted-build.yml').read_text(encoding='utf-8')
        self.assertIn('media-release-integration-20261228', flow)
        self.assertIn('.github/workflows/media-assisted-build.yml', flow)
        self.assertIn('$prefix = python tools/native-notices/gpui_v021_ordinary.py prefix --root .', flow)
        self.assertIn("$prefix -notin @('relayhush-0.2.0','relayhush-0.2.1')", flow)
        self.assertIn('git archive --format=zip "--prefix=$prefix/" "--output=$archive" $env:GITHUB_SHA', flow)
        self.assertIn('scripts/release_archive_guard.py source $archive --prefix $prefix', flow)
        self.assertIn("data=z.read(sys.argv[3]+'/'+p)", flow)
        self.assertIn('$source = Join-Path $destination $prefix', flow)
        self.assertIn('scripts/release_archive_guard.py source', flow)
        self.assertIn('Expand-Archive -LiteralPath', flow)
        self.assertIn("Test-Path -LiteralPath (Join-Path $source '.git')", flow)
        self.assertIn('voice-setup.ps1 -Action Check', flow)
        self.assertEqual(flow.count('working-directory: ${{ env.RH_SOURCE_DIR }}'), 4)
