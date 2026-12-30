"""A renderer source alternative is not an edit to the protected release audit."""
from pathlib import Path
import unittest
import tomllib
ROOT=Path(__file__).resolve().parents[1]
class ClipboardStage(unittest.TestCase):
    def baseline(self):
        cargo=(ROOT/'Cargo.toml').read_text(encoding='utf-8');lock=(ROOT/'Cargo.lock').read_text(encoding='utf-8')
        for name,version in [('libwebrtc','0.5.2'),('webrtc-sys','0.4.2')]:
            cargo=cargo.replace('[patch.crates-io]\n',f'[patch.crates-io]\n{name} = {{path="patched-upstream/{name}-{version}"}}\n');
        cargo=cargo.replace('[workspace]\n','[workspace]\nexclude = ["patched-upstream/libwebrtc-0.5.2", "patched-upstream/webrtc-sys-0.4.2"]\n')
        return cargo,lock
    def test_exact_pinned_dependency_removed_at_source_not_falsified_in_manifest_evidence(self):
        from prepare_gpui_member_sources import replacement_graph
        cargo,original=self.baseline();staged,lock=replacement_graph(cargo,original)
        before={p['name']+'@'+p['version']:p for p in tomllib.loads(original)['package']}
        after={p['name']+'@'+p['version']:p for p in tomllib.loads(lock)['package']}
        self.assertEqual(set(before)-set(after),{'seahash@4.1.0'});self.assertFalse(set(after)-set(before))
        self.assertEqual([k for k in after if before[k]!=after[k]],['gpui@0.3.0'])
        self.assertNotIn('seahash',after['gpui@0.3.0']['dependencies']);self.assertNotIn('source',after['gpui@0.3.0'])
        self.assertIn('gpui = {path="patched-upstream/gpui-0.3.0"}',staged)
        self.assertEqual((ROOT/'Cargo.lock').read_text(encoding='utf-8'),original)
    def test_rejects_repeated_or_moved_edge_wrong_archive_and_preexisting_renderer_override(self):
        from prepare_gpui_member_sources import replacement_graph,RENDERER_SHA,SEAHASH_SHA
        cargo,lock=self.baseline()
        for c,l in [(cargo,lock.replace(RENDERER_SHA,'0'*64)),(cargo,lock.replace(SEAHASH_SHA,'1'*64)),(cargo,lock.replace(' "seahash",\n',' "seahash",\n "seahash",\n')),(cargo+'\ngpui = {path="wrong"}\n',lock),(cargo,lock.replace(' "seahash",\n','').replace('name = "gpui_platform"','name = "gpui_platform"',1).replace(' "windows-core 0.62.2",',' "seahash",\n "windows-core 0.62.2",',1))]:
            with self.subTest(),self.assertRaises(ValueError):replacement_graph(c,l)
    def test_project_uses_plain_unicode_clipboard_for_its_normal_member_flows(self):
        root=ROOT/'crates/desktop/src/gpui_shell';s='\n'.join(p.read_text(encoding='utf-8') for p in root.rglob('*.rs'))
        self.assertGreaterEqual(s.count('ClipboardItem::new_string('),3)
        self.assertIn('read_from_clipboard().and_then(|item| item.text())',s)
        self.assertNotIn('ClipboardItem::new_string_with_metadata',s)
    def test_prepared_windows_job_verifies_the_plain_unicode_journey_without_publishing(self):
        wf=(ROOT/'.github/workflows/gpui-windows-prepared.yml').read_text(encoding='utf-8');probe=(ROOT/'scripts/smoke_gpui_windows.ps1').read_text(encoding='utf-8')
        for name in ('python -B scripts/rehearse_gpui_source_preflight.py','VerifyUnicodeClipboard=$true','windows-2022','windows-2025'):
            self.assertIn(name,wf)
        self.assertNotIn('actions/upload-artifact',wf)
        for name in ('$VerifyUnicodeClipboard','Рысь • café 🎧',"PasteOwn 'Написать сообщение' $plain","$_.text -ceq $plain",'WINDOWS_GPUI_UNICODE_CLIPBOARD_REAL_SERVER_RECEIPT'):
            self.assertIn(name,probe)
    def test_gui_subsystem_self_check_has_a_real_waited_owned_process(self):
        probe=(ROOT/'scripts/smoke_gpui_windows.ps1').read_text(encoding='utf-8')
        for part in ('ProcessStartInfo','RedirectStandardOutput=$true','RedirectStandardError=$true',
                     'ReadToEndAsync()','WaitForExit(30000)','ExitCode','Confirm-HeldBytes'):
            self.assertIn(part,probe)
        self.assertNotIn('(& $exe --self-check) | Out-String',probe)
        workflow=(ROOT/'.github/workflows/gpui-windows-prepared.yml').read_text(encoding='utf-8')
        self.assertIn('id: held_shader',workflow)
        self.assertIn("steps.held_shader.outcome == 'success'",workflow)

    def test_small_actual_link_rehearsal_must_pass_before_expensive_matrix(self):
        workflow=(ROOT/'.github/workflows/gpui-windows-prepared.yml').read_text(encoding='utf-8')
        probe=(ROOT/'scripts/probe_msvc_link_input.py').read_text(encoding='utf-8')
        self.assertIn('  link-input-rehearsal:',workflow)
        self.assertIn('needs: link-input-rehearsal',workflow)
        self.assertIn('raise SystemExit(1)',probe)
        self.assertNotIn('actions/upload-artifact',workflow)

    def test_ordinary_trace_filename_exactly_matches_actual_workflow_and_cargo_capture_rehearsal(self):
        workflow=(ROOT/'.github/workflows/gpui-windows-prepared.yml').read_text(encoding='utf-8')
        full=(ROOT/'scripts/probe_full_link_projection.py').read_text(encoding='utf-8')
        final=(ROOT/'scripts/build_noffmpeg_windows.py').read_text(encoding='utf-8')
        tiny=(ROOT/'scripts/probe_msvc_link_input.py').read_text(encoding='utf-8')
        self.assertIn('1> "$audit/desktop-artifacts.jsonl"',workflow)
        self.assertIn('1> "$audit/server-artifacts.jsonl"',workflow)
        self.assertIn("audit/(role+'-artifacts.jsonl')",full)
        self.assertIn("evidence/(role+'_artifacts.jsonl')",final)
        self.assertIn('fixture_cargo_verbose_capture',tiny)
        self.assertIn("cargo_target='fixture-link-capture'",tiny)

    def test_never_selects_experimental_renderer_from_reserved_gate_or_unpacked_source_wizard(self):
        for f in ('scripts/final_native_candidate.py','tools/voice-setup/voice-setup.ps1'):
            self.assertNotIn('prepare_gpui_member_sources',(ROOT/f).read_text(encoding='utf-8'))
        final=(ROOT/'scripts/final_native_candidate.py').read_text(encoding='utf-8')
        self.assertIn('prepare-and-check-native',final)
        self.assertIn('open_selection(project,stage',final)
        self.assertNotIn('stage_participant_source(',final)
