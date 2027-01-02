"""The real hosted Windows fixture must not mistake the retired attachment UI for success."""
from pathlib import Path
import unittest
ROOT=Path(__file__).resolve().parents[1]
class NativeAttachmentFixture(unittest.TestCase):
    def setUp(self):
        self.probe=(ROOT/'scripts/smoke_gpui_windows.ps1').read_text(encoding='utf-8')
        self.workflow=(ROOT/'.github/workflows/gpui-workbench.yml').read_text(encoding='utf-8')
    def test_explicit_hosted_sta_gate_and_real_owned_image_clipboard(self):
        for marker in ('[switch]$VerifyChatAttachments',"$env:GITHUB_ACTIONS -ne 'true'",'GetApartmentState()',"'STA'",'System.Windows.Forms.Clipboard]::SetImage','System.Drawing.Bitmap]::new','Confirm-ComposerFocused',"KeysOwn '^v'",'Attachment image preview'):
            self.assertTrue(marker in self.probe,marker)
        self.assertIn('-STA',self.workflow)
        self.assertIn('-VerifyChatAttachments',self.workflow)
        self.assertNotIn('Clipboard]::GetImage',self.probe)
    def test_preview_cancel_and_single_explicit_upload_use_independent_server_snapshots(self):
        for marker in ('Test-OwnedAttachmentClipboard','Assert-RoomUnchanged','Assert-ExactlyOneNewMessage','Confirm-SyntheticImagePreview','WINDOWS_GPUI_SYNTHETIC_CLIPBOARD_ATTACHMENT_PREVIEW_CANCEL_NO_SEND','WINDOWS_GPUI_SYNTHETIC_CLIPBOARD_IMAGE_EXPLICIT_SEND_ONE_ROW'):
            self.assertTrue(marker in self.probe,marker)
        test=self.probe.split('function Test-OwnedAttachmentClipboard',1)[1].split('function Test-TwoOwnedInvitations',1)[0]
        self.assertLess(test.index('Confirm-SyntheticImagePreview'),test.index("ClickOwn 'Отмена'"))
        self.assertGreaterEqual(test.count('Assert-RoomUnchanged'),3)
        self.assertEqual(test.count("ClickOwn 'Отправить изображение'"),1)
        self.assertIn('$m.image.width -ne 16',self.probe)
        self.assertIn('$m.image.height -ne 12',self.probe)
        self.assertIn('$null -ne $m.image',self.probe)
        self.assertIn('OwnedPixel',self.probe)
    def test_old_controls_rejected_and_plain_text_not_sent_until_enter(self):
        for marker in ('Assert-NoLegacyChatActions','Прикрепить изображение','Выбрать PNG','Вставить изображение','Копировать текст','👍','❤️','😂','🎉','😮','WINDOWS_GPUI_PLAIN_CTRL_V_ONCE_EXPLICIT_ENTER'):
            self.assertTrue(marker in self.probe,marker)
        test=self.probe.split('function Test-OwnedAttachmentClipboard',1)[1].split('function Test-TwoOwnedInvitations',1)[0]
        self.assertLess(test.index('Assert-RoomUnchanged $plainBaseline'),test.index("KeysOwn '{ENTER}'"))
        self.assertLess(test.index("Get-Clipboard -Raw"),test.index("KeysOwn '{ENTER}'"))
        self.assertIn('WINDOWS_GPUI_TWO_DISTINCT_FRIEND_INVITATIONS_SAME_GROUP_REPLAY_REFUSED',self.probe)

    def test_exact_powershell_rest_array_contract_precedes_real_native_fixture(self):
        self.assertIn('test_gpui_windows_attachment_rows.ps1',self.workflow)
        self.assertLess(self.workflow.index('test_gpui_windows_attachment_rows.ps1'),self.workflow.index('-VerifyChatAttachments'))
        body=self.probe.split('function Get-PrivateAttachmentRows',1)[1].split('function Get-RoomSnapshot',1)[0]
        for marker in ('foreach($row in $rows)','$rows -isnot [array]','Invalid or duplicate private message identity'):
            self.assertIn(marker,body)

    def test_attachment_caption_is_real_named_native_text_not_an_unnamed_div(self):
        surface=(ROOT/'crates/desktop/src/gpui_shell/surface.rs').read_text(encoding='utf-8')
        self.assertTrue('.id("chat-attachment-preview-caption")' in surface, "dedicated caption control missing")
        caption=surface.split('.id("chat-attachment-preview-caption")',1)[1].split(');',1)[0]
        self.assertIn('.role(Role::Label)',caption)
        self.assertIn('.aria_value(caption',caption)
        self.assertNotIn('.aria_label(caption',caption)
        self.assertIn("FindOwn 'Предпросмотр PNG-вложения · <1 КБ' 'ControlType.Text'",self.probe)
        self.assertIn("PNG attachment preview · <1 KB",self.probe)
