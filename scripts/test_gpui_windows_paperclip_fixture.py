"""Static scope contract; real Windows GUI results come only from the actual fixture."""
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
class NativePaperclipFixture(unittest.TestCase):
    def setUp(self):
        self.probe=(ROOT/'scripts/smoke_gpui_windows_paperclip.ps1').read_text(encoding='utf-8')
        self.main=(ROOT/'scripts/smoke_gpui_windows.ps1').read_text(encoding='utf-8')
        self.workflow=(ROOT/'.github/workflows/windows-chat-paperclip-diagnostic.yml').read_text(encoding='utf-8')
    def test_exact_native_dialog_and_scoped_file_control(self):
        for marker in ('GetWindow(dlg,4)==app','GetAncestor(dlg,3)==app','GetForegroundWindow()==dlg','Class(dlg)=="#32770"','Title(dlg)==title','GetDlgItem(dlg,accept?1:2)','ClickApp','ValuePattern]::Pattern','SetValue($knownPath)','Value -ieq $knownPath','Exact($dlg,$h,$p.Id,$dialogTitle)','AutomationIdProperty,\'1148\'','GetDlgCtrlID(host)==1148','IsChild(host,edit)','ExactFilenameChild','WriteKnownFilename','QueryTextLength','READBACK_LENGTH_MISMATCH'):
            self.assertIn(marker,self.probe)
        self.assertIn('WINDOWS_GPUI_PAPERCLIP_FILENAME_UIA_ID1148_MISSING',self.probe)
        self.assertIn('WINDOWS_GPUI_PAPERCLIP_FILENAME_UIA_EXACT_READBACK',self.probe)
        self.assertIn('WINDOWS_GPUI_PAPERCLIP_FILENAME_NATIVE_',self.probe)
        self.assertIn('WINDOWS_GPUI_PAPERCLIP_DIALOG_OPEN_ACTIVATED',self.probe)
        for forbidden in ('SendKeys]','Clipboard]::SetImage','Get-Clipboard','Set-Clipboard','upload-artifact','RELAYHUSH_PICKER_LAB',"$names=@('File name:'",'CDM_SETCONTROLTEXT,'):
            self.assertNotIn(forbidden,self.probe)
    def test_nested_hosts_must_converge_without_choosing_first(self):
        for marker in ('ConvergedUniqueEdit','ConvergenceSelfTest','FilenameProbe','ResolveFilename','RevalidateFilename','HOST_COUNT_LIMIT','EDIT_COUNT_LIMIT','CONVERGED','DistinctEdits','ComboExHosts','NATIVE_COUNTS_'):
            self.assertIn(marker,self.probe)
        self.assertNotIn('if(hosts.Count!=1)',self.probe)
        self.assertNotIn('IntPtr host=hosts[0]',self.probe)
        self.assertIn('if(![RelayPaperclipDialog]::ConvergenceSelfTest())',self.workflow)
        self.assertIn('ID1148_AMBIGUOUS',self.probe)

    def test_real_cancel_preview_send_and_exact_pixels(self):
        for marker in ('WINDOWS_GPUI_PAPERCLIP_NATIVE_DIALOG_CANCEL_NO_SEND','WINDOWS_GPUI_PAPERCLIP_FILE_SELECTION_PREVIEW_CANCEL_NO_SEND','WINDOWS_GPUI_PAPERCLIP_EXPLICIT_SEND_EXACTLY_ONE_AND_CANONICAL_PIXELS','Assert-ExactlyOneNewMessage','Actual paperclip','Complete-OwnedPaperclipDialog $dlg $false','Assert-UploadedPaperclipPixels','GetPixel($x,$y).ToArgb()','-MaximumRedirection 0'):
            self.assertIn(marker,self.probe)
        self.assertEqual(self.probe.count("ClickOwn 'Отправить изображение'"),1)
        self.assertEqual(self.probe.count('Confirm-SyntheticImagePreview -FromPicker'),2)
        self.assertGreaterEqual(self.probe.count('Assert-RoomUnchanged $baseline'),4)
        self.assertIn('if($VerifyChatAttachments){Test-OwnedAttachmentClipboard}',self.main)
        self.assertIn("$caption=FindOwn 'Предпросмотр PNG-вложения · <1 КБ' 'ControlType.Text'",self.main)
        self.assertIn('Expected visible owned image preview caption',self.main)
        self.assertIn('WINDOWS_GPUI_SYNTHETIC_PICKER_PREVIEW_CAPTION_ROLE',self.main)
        self.assertIn('WINDOWS_GPUI_SYNTHETIC_CLIPBOARD_PREVIEW_CAPTION_ROLE',self.main)
        self.assertNotIn('Предпросмотр PNG-вложения · 0.0 MB',self.main)
        self.assertLess(self.main.index('Authenticated message from the real GPUI client did not reach the private server'),self.main.index('Test-OwnedAttachmentPaperclip'))
    def test_workflow_is_independent_and_exports_nothing(self):
        self.assertIn("branches: ['diagnostic/windows-chat-paperclip-20270102-r3']",self.workflow)
        self.assertIn('contents: read',self.workflow)
        self.assertIn('windows-2022',self.workflow)
        self.assertIn('7dd99eef4c285f56b459cf37df22d7974e6ec312',self.workflow)
        self.assertIn('-STA',self.workflow)
        self.assertIn('-VerifyChatPaperclip',self.workflow)
        self.assertNotIn('upload-artifact',self.workflow)
        self.assertNotIn('workflow_dispatch',self.workflow)
        self.assertNotIn('pull_request',self.workflow)
if __name__=='__main__':unittest.main()
