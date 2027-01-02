import copy
import unittest
from unittest.mock import patch,Mock
from gui_sender_focused import PHASES,exact_scope,valid_phase,tightly_covered,run
class Focused(unittest.TestCase):
    def rows(self):
        return [{'identity':f'user-{i}.'+'a'*32,'state':'ACTIVE','tracks':[{'source':'MICROPHONE','sid':f'track-{i}','muted':False}]} for i in (1,2,3)]
    def test_exact_lease_and_publication_relations(self):
        accounts={'a':1,'b':2,'c':3}
        rows=self.rows();first=exact_scope(rows,accounts)
        self.assertTrue(valid_phase(first,None,PHASES[0]))
        rows[1]['tracks']=[]
        second=exact_scope(rows,accounts)
        self.assertTrue(valid_phase(second,first,PHASES[1]))
        rows[0]['tracks'][0]['sid']='new-track'
        third=exact_scope(rows,accounts)
        self.assertTrue(valid_phase(third,second,PHASES[2]))
        self.assertFalse(valid_phase(third,first,PHASES[1]))
        self.assertFalse(valid_phase(second,second,PHASES[2]))
        for role in (0,1,2):
            changed=copy.deepcopy(rows);changed[role]['identity']=f'user-{role+1}.'+'b'*32
            self.assertFalse(valid_phase(exact_scope(changed,accounts),second,PHASES[2]))
        for malformed in (rows+[rows[0]],rows[:2],self.rows()[:2]+[{'identity':'user-3','state':'ACTIVE','tracks':[]}]):
            self.assertIsNone(exact_scope(malformed,accounts))
    def test_long_bracket_or_unknown_receiver_refused(self):
        class Clock:
            def summary(self,role,expected):return (20,40,130,1020,2020,50)
        sender={'elapsed_ms':2030,'duration_ms':2010}
        receiver={k:1 for k in ('same','pub','sub','enabled','packets','bytes','rms_ppm')}
        receiver.update(muted=0,concealed=0,inserted=0,removed=0,duration_ms=2000)
        self.assertTrue(tightly_covered(Clock(),(30,2030,20),sender,receiver,(30,40)))
        self.assertFalse(tightly_covered(Clock(),(30,3397,20),sender,receiver,(30,40)))
        self.assertFalse(tightly_covered(Clock(),(30,2030,20),sender|{'duration_ms':3410},receiver,(30,40)))
        self.assertFalse(tightly_covered(Clock(),(30,2030,20),sender,receiver|{'same':0},(30,40)))
        self.assertFalse(tightly_covered(Clock(),(30,2030,20),None,receiver,(30,40)))
        self.assertFalse(tightly_covered(Clock(),(30,2030,20),sender,receiver,(201,40)))
        self.assertFalse(tightly_covered(Clock(),(30,2030,20),sender,receiver,(30,251)))
        self.assertFalse(tightly_covered(Clock(),(30,2030,20),sender,receiver,None))

    def test_exact_once_action_order_and_unknown_result(self):
        accounts={'a':1,'b':2,'c':3}
        rows=self.rows();first=exact_scope(rows,accounts)
        rows[1]['tracks']=[];second=exact_scope(rows,accounts)
        rows[0]['tracks'][0]['sid']='new-track';third=exact_scope(rows,accounts)
        a,b=Mock(),Mock();a.bottom.return_value=100;b.bottom.return_value=100
        snapshot=Mock(side_effect=[first,first,second,second,third,third])
        with patch('gui_sender_focused.measure',return_value=None) as meter,patch('gui_sender_focused.time.sleep'),patch('builtins.print'):
            with self.assertRaisesRegex(Exception,'FAIL_FOCUSED_COMPARISON_UNKNOWN'):
                run(None,None,None,None,None,a,b,snapshot)
        self.assertEqual(meter.call_count,3)
        self.assertEqual(snapshot.call_count,6)
        b.click_label.assert_called_once_with('Deafen','FOCUSED_B_DEAFEN_NOT_VISIBLE',min_y=100)
        a.mute.assert_called_once();a.unmute.assert_called_once()
        self.assertEqual(b.locate.call_count,2)
        snapshot=Mock(side_effect=[first,first,third])
        with patch('gui_sender_focused.measure',return_value=None) as meter,patch('gui_sender_focused.time.sleep'),patch('builtins.print'):
            with self.assertRaisesRegex(Exception,'FAIL_FOCUSED_SCOPE'):
                run(None,None,None,None,None,Mock(),Mock(),snapshot)
        self.assertEqual(meter.call_count,1)
