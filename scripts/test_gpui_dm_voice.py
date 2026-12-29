import unittest
from run_sfu_loopback_lab import LabError
from run_gpui_dm_voice import validate_routes, fixture_turn_config

class GpuiDirectVoice(unittest.TestCase):
    def test_scoped_relay_configuration_has_no_listener_on_host_or_default(self):
        conf=fixture_turn_config('fixturekey'*5,'/tmp/owned-fixture')
        self.assertIn('listening-ip=192.0.2.1\n',conf);self.assertIn('relay-ip=192.0.2.1\n',conf)
        self.assertIn('no-multicast-peers\n',conf);self.assertIn('no-loopback-peers\n',conf)
        self.assertNotIn('0.0.0.0',conf)
        for val in ('','x\nno-auth','/bad'):
            with self.assertRaises(LabError):fixture_turn_config(val,'/tmp/owned-fixture')
    def test_real_distinct_leases_and_both_user_ids_required(self):
        users={'a':{'user_id':3},'b':{'user_id':9}}
        members=[{'user_id':3,'direct':False},{'user_id':9,'direct':False}]
        row={'route':'relay','route_epoch':'B'*43,'members':members,'lease':'first'}
        good={'a':row,'b':dict(row,lease='second')}
        validate_routes(good,users)
        for change in ({'lease':'first'},{'route':'direct'},{'route_epoch':'C'*43},{'members':members[:1]},
                       {'members':[members[0],dict(members[1],direct=True)]}):
            with self.assertRaises(LabError):validate_routes({'a':row,'b':dict(good['b'],**change)},users)

class DmOwnedAudioScope(unittest.TestCase):
    def test_dm_uses_existing_owned_gui_audio_root_without_relaxing_host_rejection(self):
        from run_gpui_dm_voice import DM_FIXTURE_PREFIX
        from run_native_gui_voice_lab import choose_owned_fixture_defaults
        self.assertTrue(DM_FIXTURE_PREFIX.startswith('rhgui-'))
        for socket in ('unix:/tmp/rhgpuidm-old/a/pulse.sock','unix:/run/user/1000/pulse/native'):
            with self.assertRaisesRegex(LabError,'FAIL_GUI_UNEXPECTED_PULSE_SOCKET'):
                choose_owned_fixture_defaults({'PULSE_SERVER':socket},'system-default')
