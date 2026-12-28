"""Private X-server readiness is retried, never redirected to another display."""
import subprocess, unittest
from unittest.mock import Mock
from pathlib import Path
import run_native_gui_voice_lab as gui
class Display(unittest.TestCase):
    def test_settings_nav_prefers_only_complete_modal_column_not_chat_or_content(self):
        points={'Account':[(313,174),(52,850)],'Voice':[(305,212),(610,210)],'Screen':[(305,249)],'Updates':[(315,288)]}
        self.assertEqual(gui.settings_voice_choice(points,1400,900),(305,212))
        self.assertIsNone(gui.settings_voice_choice(dict(points,Screen=[(305,149)]),1400,900))
        self.assertIsNone(gui.settings_voice_choice(dict(points,Voice=[(80,212),(610,210)]),1400,900))
        self.assertIsNone(gui.settings_voice_choice(dict(points,Voice=[(305,212),(335,213)]),1400,900))
    def test_private_login_requires_caption_and_exact_placeholder_at_owned_form_not_notice(self):
        self.assertEqual(gui.private_field_point([(440,381)],[(494,409)]),(494,409))
        for caption,placeholder in (([],[(494,409)]), ([(440,381)],[]), ([(440,381)],[(426,290)]),
                                  ([(440,381),(550,507)],[(494,409)]), ([(440,381)],[(880,411)])):
            self.assertIsNone(gui.private_field_point(caption,placeholder))
    def test_connect_after_input_requires_same_form_and_enabled_button_below_known_field(self):
        self.assertEqual(gui.private_submit_point((495,407),[(590,455)]),(590,455))
        self.assertIsNone(gui.private_submit_point((495,407),[(590,255)]))
        self.assertIsNone(gui.private_submit_point((495,407),[]))
        self.assertIsNone(gui.private_submit_point((495,407),[(590,455),(590,467)]))
    def test_release_requires_duplex_real_control_gui_and_private_windows_user_paths(self):
        workflows=Path(__file__).resolve().parents[1]/'.github'/'workflows'
        s=(workflows/'ci.yml').read_text(); deps=s.split('  publish-alpha:',1)[1].split('needs: [',1)[1].split(']',1)[0].split(', ')
        for gate,wf in [('verify-native-call-ui','native-gui-voice-lab.yml'),('verify-opt-in-credential','remembered-credential-lab.yml'),('verify-avatar-picker','avatar-picker-select-lab.yml')]:
            self.assertIn(gate,deps);self.assertIn('workflow_call:',(workflows/wf).read_text());self.assertIn('uses: ./.github/workflows/'+wf,s.split('  '+gate+':',1)[1].split('  verify-',1)[0]);
    def test_real_device_sections_must_be_single_source_and_ordered_before_scoping(self):
        real={'in':[(310,230)],'out':[(316,356)]}
        box=gui.device_list_rect(real,1400,900)
        self.assertIsNotNone(box)
        self.assertEqual(gui.named_device_in_section([(304,294),(302,488)],real,'in',box),[(304,294)])
        self.assertEqual(gui.named_device_in_section([(304,294),(302,488)],real,'out',box),[(302,488)])
        for bad in ({'in':[],'out':[(316,356)]},{'in':[(310,401)],'out':[(316,356)]},
                    {'in':[(310,230),(555,230)],'out':[(316,356)]},
                    {'in':[(310,230)],'out':[(840,356)]}):
            self.assertIsNone(gui.device_list_rect(bad,1400,900))
    def test_configured_default_and_deliberately_unselected_device_runs_are_independent(self):
        for mode,expected in [('system-default',('mic','out')),('named',('alt','altfeed'))]:
            self.assertEqual(gui.expected_virtual_defaults(mode),expected)
        with self.assertRaises(gui.LabError):gui.expected_virtual_defaults('fallback-on-error')
        workflow=(Path(__file__).resolve().parents[1]/'.github'/'workflows'/'native-gui-voice-lab.yml').read_text()
        self.assertIn('GUI_DEVICE_MODE: system-default',workflow)
        self.assertIn('GUI_DEVICE_MODE: named',workflow)
        self.assertGreaterEqual(workflow.count('run_isolated_native_gui_voice.sh'),2)
        self.assertNotIn('continue-on-error',workflow)
    def test_exact_device_must_be_inside_input_or_output_section_not_a_repeated_word(self):
        r=(300,100,600,500)
        h={'in':[(390,155)],'out':[(395,290)]}
        both=[(425,190),(425,320)]
        self.assertEqual(gui.named_device_in_section(both,h,'in',r),[(425,190)])
        self.assertEqual(gui.named_device_in_section(both,h,'out',r),[(425,320)])
        self.assertEqual(gui.named_device_in_section(both,{'in':[],'out':[]},'out',r),[])
        self.assertEqual(gui.named_device_in_section([(420,180),(420,205)],h,'in',r),[(420,180),(420,205)])
    def test_fresh_authenticated_leases_required_for_every_participant(self):
        self.assertTrue(gui.distinct_renewed_leases({'a':'old1','b':'old2'},{'a':'new1','b':'new2'}))
        for bad in ({'a':'old1','b':'new2'},{'a':'new','b':'new'},{'a':'new'},{'a':'','b':'new'},{'a':'old2','b':'new'}):
            self.assertFalse(gui.distinct_renewed_leases({'a':'old1','b':'old2'},bad))
    def test_private_ocr_truncated_tsv_rows_have_no_label_and_do_not_hide_valid_control(self):
        rows=[{'text':None},{'text':'Mute','left':'10','top':'20','width':'40','height':'20','block_num':'1','par_num':'1','line_num':'1'}]
        self.assertEqual(gui.label_boxes(rows,'Mute'),[(15,15)])
    def test_lobby_navigation_requires_exact_sidebar_label_then_central_room_identity_or_action(self):
        class Fake:
            role='a'
            def dimensions(self):return (1400,900)
            def words(self,*args,**kwargs):return []
            def crop_read(self,rect,label,*args,**kwargs):return [(430,104)] if label=='Lobby' and rect[0]>=270 else []
        gui.Gui.confirm_channel_header(Fake())
    def test_slow_initial_display_can_become_ready_without_changing_auth_or_endpoint(self):
        env={'DISPLAY':':91','XAUTHORITY':'own-only'}
        probe=Mock(side_effect=[subprocess.TimeoutExpired('xdpyinfo',3),subprocess.CompletedProcess(['xdpyinfo'],1),subprocess.CompletedProcess(['xdpyinfo'],0)])
        gui.wait_private_x11(Mock(poll=Mock(return_value=None)),env,'.',probe,Mock(side_effect=[0,1,3,7]),lambda _:None)
        self.assertEqual(len(probe.call_args_list),3)
        for args,kwargs in probe.call_args_list:
            self.assertEqual(args[0],['xdpyinfo']);self.assertIs(kwargs['env'],env);self.assertLessEqual(kwargs['timeout'],3)
    def test_abandoned_or_expired_display_fails_closed(self):
        p=Mock(poll=Mock(return_value=4))
        with self.assertRaisesRegex(gui.LabError,'STARTUP'):gui.wait_private_x11(p,{},'.',Mock(),Mock(side_effect=[0,1]),lambda _:None)
        with self.assertRaisesRegex(gui.LabError,'READY'):gui.wait_private_x11(Mock(poll=Mock(return_value=None)),{},'.',Mock(),Mock(side_effect=[0,31]),lambda _:None)
