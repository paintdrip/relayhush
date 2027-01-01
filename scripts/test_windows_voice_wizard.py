"""Contract alongside the actual Windows-native UI automation and compilation gate."""
import io, unittest, zipfile
from pathlib import Path
import release_archive_guard as guard
ROOT=Path(__file__).resolve().parents[1]
LAUNCH='SETUP-VOICE-WINDOWS.cmd'
SOURCE='tools/voice-setup/Wizard.cs'
class WizardContract(unittest.TestCase):
    def test_personal_export_is_gated_and_windows_opens_the_extraction(self):
        wizard=(ROOT/SOURCE).read_text(encoding="utf-8")
        probe=(ROOT/'tools/voice-setup/test-voice-wizard.ps1').read_text(encoding="utf-8")
        self.assertIn('portable.Enabled=!running&&verified',wizard)
        self.assertIn('ExportPersonalZip(heldDesktop,root)',wizard)
        self.assertIn('File.Move(temp,output)',wizard)
        self.assertNotIn('CreateFromDirectory',wizard)
        for marker in ('Use-Button $portable','Relayhush.settings.json','WIZARD_PORTABLE_MOVED_PASS',
                       'Expand-Archive -LiteralPath $zip','ExpectedDesktopHash'):
            self.assertIn(marker,probe)

    def test_returning_user_can_verify_and_open_without_rebuilding(self):
        wizard=(ROOT/SOURCE).read_text(encoding="utf-8")
        self.assertIn('verify.Click+=delegate{StartPhase("Verify",true);}',wizard)
        self.assertIn('if(openAfterVerify && verified) launch.PerformClick();',wizard)
        self.assertIn('else if(finished=="Build"&&!halt) { StartPhase("Verify"); return; }',wizard)
        self.assertIn('if(name=="Verify") HoldCandidate();',wizard)
        self.assertIn('File.Exists(desktop)&&File.Exists(server)',wizard)
        self.assertIn('Проверить и открыть',wizard)
    def archive(self, extra):
        b=io.BytesIO()
        with zipfile.ZipFile(b,'w') as z:
            for n in ('Cargo.toml','Cargo.lock','LICENSE','README.md',*extra):
                z.writestr('rh/'+n,'first party visual setup source\n')
        b.seek(0)
        return zipfile.ZipFile(b)
    def test_exact_two_source_files_allowed_but_no_general_launchers_or_binaries(self):
        with self.archive([LAUNCH,SOURCE]) as z: guard.verify_source(z,'rh')
        for other in ('other.cmd','tools/voice-setup/other.cmd','tools/voice-setup/other.cs','tools/voice-setup/Wizard.exe'):
            with self.subTest(other=other),self.archive([other]) as z,self.assertRaises(ValueError):
                guard.verify_source(z,'rh')
    def test_wrapper_is_plain_small_first_party_system_compilation_not_an_installer(self):
        self.assertTrue((ROOT/LAUNCH).is_file())
        cmd=(ROOT/LAUNCH).read_text(encoding='ascii').lower()
        for value in ('csc.exe','/target:winexe','tools\\voice-setup\\wizard.cs','disabledelayedexpansion'):
            self.assertIn(value,cmd)
        for value in ('http:', '-executionpolicy', 'unblock-file','curl ', 'certutil', 'msiexec','powershell -enc','runas'):
            self.assertNotIn(value,cmd)
        s=(ROOT/SOURCE).read_text(encoding='utf-8')
        for value in ('NetworkConsent','BuildAndVerify','CheckTools','VerifyExisting','LaunchVerified','-DownloadSdk -AllowNetwork','UseShellExecute = false','voice-setup.ps1'):
            self.assertIn(value,s)
        self.assertNotIn('-ExecutionPolicy',s)
    def test_genuine_windows_ui_drives_released_entrypoint_from_unpacked_source(self):
        wf=(ROOT/'.github/workflows/media-assisted-build.yml').read_text(encoding='utf-8')
        self.assertIn('test-voice-wizard.ps1',wf)
        self.assertTrue((ROOT/'tools/voice-setup/test-voice-wizard.ps1').is_file())
        w=(ROOT/'tools/voice-setup/test-voice-wizard.ps1').read_text(encoding='utf-8')
        for value in (LAUNCH,'System.Windows.Automation','InvokePattern','TogglePattern','WIZARD_SOURCE_BUILD_VERIFIED'):
            self.assertIn(value,w)
    def test_progress_uses_visible_taskbar_caption_not_automation_of_optional_readonly_log(self):
        ui=(ROOT/SOURCE).read_text(encoding='utf-8')
        probe=(ROOT/'tools/voice-setup/test-voice-wizard.ps1').read_text(encoding='utf-8')
        for title in ('Инструменты готовы | Relayhush','Голосовая сборка проверена | Relayhush'):
            self.assertIn(title,ui); self.assertIn(title,probe)
        self.assertIn('MainWindowTitle',probe)
        self.assertNotIn("$log = Find-OwnControl 'BuildLog'",probe)
    def test_inbox_winforms_provider_fallback_only_named_child_button_of_own_window(self):
        lab=(ROOT/'tools/voice-setup/test-voice-wizard.ps1').read_text(encoding='utf-8')
        for marker in ('EnumChildWindows','GetWindowThreadProcessId','IsChild','SendMessageTimeout','BM_GETCHECK','BM_CLICK','TryGetCurrentPattern','WindowsForms10.BUTTON.'):
            self.assertIn(marker,lab)
        self.assertNotIn('SendKeys',lab)
    def test_owner_drawn_consent_is_proved_by_live_build_enable_disable_enable(self):
        lab=(ROOT/'tools/voice-setup/test-voice-wizard.ps1').read_text(encoding='utf-8')
        for marker in ('WM_LBUTTONDOWN','WM_LBUTTONUP','CheckBoxClick','WIZARD_OPT_IN_REVOCATION_CONFIRMED'):
            self.assertIn(marker,lab)
        self.assertNotIn("throw 'Opt-in checkbox failed to change'",lab)
    def test_normal_source_entry_requires_gpui_and_is_separate_from_historical_dx12(self):
        helper=(ROOT/'tools/voice-setup/voice-setup.ps1').read_text(encoding='utf-8')
        flavor=ROOT/'tools/voice-setup/member-flavour.ps1'
        self.assertTrue(flavor.is_file(),'missing independently testable member/legacy build selector')
        f=flavor.read_text(encoding='utf-8')
        for line in ('relayhush-desktop/gpui-shell','relayhush-desktop/voice-vp8-only',
                     'Windows GPUI D3D11 renderer selected','Windows native DX12 renderer compiled','GPUI workbench compiled'):
            self.assertIn(line,f)
        self.assertIn('Get-VoiceSourceFeatures',helper)
        self.assertIn('Test-VoiceSourceSelfCheck',helper)
        self.assertIn('voice-assisted-legacy-dx12',helper)
        lab=(ROOT/'.github/workflows/windows-voice-entry-lab.yml').read_text(encoding='utf-8')
        self.assertIn('voice-assisted-legacy-dx12',lab)
        gui=(ROOT/SOURCE).read_text(encoding='utf-8')
        self.assertNotIn('-WindowsNativeRenderer',gui)
    def test_same_local_files_remain_held_and_real_button_opens_first_run_not_a_shell(self):
        wizard=(ROOT/SOURCE).read_text(encoding='utf-8')
        test=(ROOT/'tools/voice-setup/test-voice-wizard.ps1').read_text(encoding='utf-8')
        for marker in ('FileShare.Read','HoldCandidate','ReleaseCandidate','FormClosed'):
            self.assertIn(marker,wizard)
        for marker in ('Use-Button $launch','Ссылка-приглашение','Ваше имя','ExpectedDesktopHash',
                       'WIZARD_OPENED_EXACT_GPUI_INVITE_WINDOW','ERROR_SHARING_VIOLATION'):
            self.assertIn(marker,test)
        self.assertNotIn('$window.FindFirst([System.Windows.Automation.TreeScope]::Subtree',test)
    def test_owned_launched_process_is_pinned_before_verified_native_close(self):
        probe=(ROOT/'tools/voice-setup/test-voice-wizard.ps1').read_text(encoding='utf-8')
        child=probe[probe.index('Use-Button $launch'):probe.index('# The independent next CI step')]
        for part in ('[RhOwnButton]::PinMember','[RhOwnButton]::CloseMember','[RhOwnButton]::ExitFrom'):
            self.assertIn(part,child)
        self.assertLess(child.index('::PinMember'),child.index('::CloseMember'))
        self.assertLess(child.index('Get-FileHash'),child.index('::CloseMember'))
        self.assertLess(child.index('::CloseMember'),child.index('::ExitFrom'))
        for part in ('SYNCHRONIZE|PROCESS_QUERY_LIMITED_INFORMATION','GetProcessId','WaitForSingleObject','GetExitCodeProcess','GetAncestor','IsWindowVisible','safeMember.Dispose()'):
            self.assertIn(part,probe)
        self.assertNotIn('$pattern.Close()',child)
        self.assertNotIn('Kill()',child)
    def test_members_never_receive_operator_environment_from_either_launcher(self):
        keys=('RELAYHUSH_BIND','RELAYHUSH_DB','RELAYHUSH_TURN_SHARED_SECRET','RELAYHUSH_TURN_URL',
              'RELAYHUSH_LIVEKIT_KEY','RELAYHUSH_LIVEKIT_SECRET','RELAYHUSH_LIVEKIT_URL','RELAYHUSH_LIVEKIT_UPSTREAM')
        for path in (SOURCE,'tools/voice-setup/voice-setup.ps1'):
            data=(ROOT/path).read_text(encoding='utf-8')
            section=data.split('ProcessStartInfo(desktop)' if path==SOURCE else '$psi = [Diagnostics.ProcessStartInfo]::new($desktop)',1)[1]
            section=section.split('Process.Start(pi)' if path==SOURCE else '$gui = [Diagnostics.Process]::Start($psi)',1)[0]
            self.assertTrue(all(k in section for k in keys),path)
    def test_source_verify_expects_gateway_origin_and_lease_identity(self):
        verify=(ROOT/'tools/voice-setup/voice-setup.ps1').read_text(encoding='utf-8').split('function Verify-NativeLocalBuild',1)[1]
        self.assertIn('$expectedGateway = "ws://127.0.0.1:$port"',verify)
        self.assertIn('$tokenResponse.url -cne $expectedGateway',verify)
        self.assertNotIn('$tokenResponse.url -ne $url',verify)
        self.assertIn('$expectedSubject',verify)
        self.assertIn('$claims.sub -cne $expectedSubject',verify)
        self.assertIn('JWT signature mismatch',verify)
        self.assertIn('Outsider call authorization not denied',verify)
    def test_first_screen_separates_source_release_from_legacy_text_binary(self):
        s=(ROOT/'README.md').read_text(encoding='utf-8')
        download='relayhush-0.1.0-alpha.2-windows-x64-text-preview.zip'
        source='releases/download/v0.2.0/relayhush-0.2.0-source.zip'
        self.assertIn(source,s[:2100])
        self.assertLess(s.index(source),s.index(download))
        self.assertIn('SETUP-VOICE-WINDOWS.cmd',s[:2100])
        self.assertIn('no prebuilt EXE',s[:2100])
        self.assertTrue(download in s[:2100],'the only real member download must precede developer build recipes')
        self.assertIn('GPUI',s[:2100]);self.assertIn('text-only',s[:2100].lower())
        self.assertNotIn('cargo run',s[:s.index(download)])
        self.assertNotIn('Windows source ZIP',s[:s.index(download)])
if __name__=='__main__':unittest.main()
