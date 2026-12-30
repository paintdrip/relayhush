"""Preserve original two-user verdict and distinguish sustained loss from phase cancellation."""
import array,contextlib,io,math,unittest
from unittest.mock import patch
from run_sfu_loopback_lab import LabError
import gui_sfu_pair_gate as gate

def tone(freq, phase_swaps=False):
    cell=array.array('h',(round(3200*math.sin(2*math.pi*freq*i/48000)*(-1 if phase_swaps and (i//4800)%2 else 1))
                          for i in range(48000))).tobytes()
    return cell+cell

class OriginalGate(unittest.TestCase):
    def test_passing_input_and_muted_receivers_stay_quiet(self):
        z=bytes(192000)
        for stage,a,b in [('START_MUTED',z,z),('BOTH_LIVE',tone(700),tone(400)),('A_MIC_OFF',tone(700),z),('REJOIN_MUTED',z,z)]:
            out=io.StringIO()
            with contextlib.redirect_stdout(out):gate.verify(stage,{'a':a,'b':b})
            self.assertEqual(out.getvalue(),'')
    def test_short_phase_not_same_as_wholly_missing_signal(self):
        out=io.StringIO()
        with contextlib.redirect_stdout(out),self.assertRaisesRegex(LabError,'^FAIL_AUDIO_REMOTE_SPECTRUM$'):
            gate.verify('AFTER_IDLE_DUPLEX',{'a':tone(700,True),'b':bytes(192000)})
        rows=out.getvalue().splitlines();self.assertEqual(len(rows),2)
        self.assertIn('AFTER_IDLE_DUPLEX a expected=on first_failed=a',rows[0])
        self.assertIn('one_second_peer=0,0',rows[0]);self.assertIn('last_100ms_peer=3200,3200,3200',rows[0])
        self.assertIn('AFTER_IDLE_DUPLEX b expected=on first_failed=a',rows[1]);self.assertIn('last_100ms_peer=0,0,0',rows[1])
    def test_numeric_observer_error_never_replaces_primary_failure(self):
        sentinel=LabError('FAIL_AUDIO_MUTE_NEGATIVE_CONTROL')
        out=io.StringIO()
        with patch.object(gate.lab,'verify_audio',side_effect=sentinel) as check,patch.object(gate,'describe',side_effect=ValueError('not-public')),contextlib.redirect_stdout(out):
            with self.assertRaises(LabError) as found:gate.verify('START_MUTED',{'a':bytes(192000),'b':bytes(192000)})
        self.assertIs(found.exception,sentinel);self.assertEqual(check.call_count,1)
        self.assertNotIn('not-public',out.getvalue());self.assertNotIn('expected=on',out.getvalue())
    def test_unknown_phase_shape_and_extra_tracks_refuse_without_values(self):
        for stage,raw in [('external/private?',{'a':bytes(192000),'b':bytes(192000)}),('BOTH_LIVE',{'a':bytes(20),'b':bytes(192000)}),('BOTH_LIVE',{'a':bytes(192000),'b':bytes(192000),'unknown':1})]:
            with self.subTest(stage=stage),self.assertRaisesRegex(LabError,'^FAIL_GUI_TWO_MEMBER_OBSERVATION_SCOPE$'):
                gate.verify(stage,raw)
if __name__=='__main__':unittest.main()
