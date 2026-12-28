"""Contract alongside the actual Windows-native UI automation and compilation gate."""
import io, unittest, zipfile
from pathlib import Path
import release_archive_guard as guard
ROOT=Path(__file__).resolve().parents[1]
LAUNCH='SETUP-VOICE-WINDOWS.cmd'
SOURCE='tools/voice-setup/Wizard.cs'
class WizardContract(unittest.TestCase):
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
if __name__=='__main__':unittest.main()
