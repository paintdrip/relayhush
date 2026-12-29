import unittest
from unittest.mock import patch

class ReadyCaptureContract(unittest.TestCase):
    def test_requires_contiguous_original_reader_counts_from_every_exact_private_role(self):
        from gui_ready_capture import ReadyClock
        clock=ReadyClock(('a','b'),0.)
        for r in ('a','b'):clock.started(r,.001)
        clock.read('a',9600,.101);clock.read('b',9598,.102)
        clock.read('c',9600,.102);self.assertFalse(clock.ready.is_set())
        clock.read('b',9600,.103);self.assertTrue(clock.ready.is_set())
        self.assertAlmostEqual(clock.ready_at,.103)
        clock.read('a',9900,.120);self.assertAlmostEqual(clock.ready_at,.103)
    def test_never_confirms_nonmonotonic_failed_or_partial_open(self):
        from gui_ready_capture import ReadyClock
        clock=ReadyClock(('a','b'),0.);clock.started('a',.1);clock.started('b',.15)
        clock.read('a',9600,.2);clock.read('b',500,.199);clock.read('b',9600,.16)
        self.assertFalse(clock.ready.is_set())
    def test_refuses_foreign_socket_or_unbounded_duration_before_starting_any_reader(self):
        from gui_ready_capture import ContinuousCapture
        from unittest.mock import Mock
        with patch('gui_ready_capture.speech.check_scope',side_effect=ValueError('bad scope')),patch('gui_ready_capture.lab.capture') as read:
            with self.assertRaises((ValueError,TypeError)):ContinuousCapture(None,{'a':{},'b':{}},seconds=9,inputs=False)
            with self.assertRaises((ValueError,TypeError)):ContinuousCapture(None,{'a':{},'b':{}},seconds=14,inputs=False)
            read.assert_not_called()

class SeparateMemberChecks(unittest.TestCase):
    def test_strict_separate_reader_never_accepts_a_missing_phrase_section_timing_or_local_input(self):
        from gui_speech_call import check_prearmed
        from run_sfu_loopback_lab import LabError
        from unittest.mock import Mock,patch
        pcm={r:bytes(19200) for r in ('b_input','a','c')}
        reader=Mock();reader.clock.ready_at=8.;reader.clock.summary.return_value=[0,5,100]
        reference=b'private synthetic'
        full={'hit':True,'score':.96,'foil':.08}
        parts=[dict(hit=True,score=.95) for _ in range(3)]
        with patch('gui_speech_call.match',return_value=full),patch('gui_speech_witness.section_matches',return_value=parts):
            check_prearmed('b',reference,pcm,{'a':True,'c':True},reader,10.,10.65,report=False)
            with self.assertRaises(LabError):check_prearmed('b',reference,pcm,{'a':True,'c':True},reader,9.,10.65,report=False)
            with self.assertRaises(LabError):check_prearmed('b',reference,pcm,{'a':True,'c':True},reader,10.,12.5,report=False)
            with self.assertRaises(LabError):check_prearmed('b',reference,{k:v for k,v in pcm.items() if k!='b_input'},{'a':True,'c':True},reader,10.,10.65,report=False)
            parts[0]['hit']=False
            with self.assertRaises(LabError):check_prearmed('b',reference,pcm,{'a':True,'c':True},reader,10.,10.65,report=False)
    def test_three_distinct_workloads_are_required_after_build_not_retries_or_replacements(self):
        from pathlib import Path
        root=Path(__file__).resolve().parents[1]
        selectors=[r.strip() for r in (root/'.github/workflows/gpui-participant-mix.yml').read_text(encoding='utf-8').splitlines() if 'run: bash scripts/run_isolated_gpui_mix.sh ' in r]
        run='run: bash scripts/run_isolated_gpui_mix.sh '
        self.assertEqual(selectors[:3],[run+w for w in ('tones','speech','speech-continuous')])
        self.assertEqual(selectors[3:],[run+w for w in ('tones-control','tones-overlap','speech-covered')])
        wf=(root/'.github/workflows/gpui-participant-mix.yml').read_text(encoding='utf-8')
        extra=wf[wf.index('      - name: Only after original failure'):]
        self.assertIn("steps.original.outcome == 'failure'",extra)
        self.assertNotIn('continue-on-error',wf)
