import json
import unittest
from gui_mix_witness import ParticipantWitness, private_source_levels, scope
from run_sfu_loopback_lab import LabError, mint_credentials, decode_segment

class MixWitness(unittest.TestCase):
    def setUp(self):
        self.w=ParticipantWitness(mint_credentials(),42123,'/api/spaces/7/call',{'a':{'user_id':42},'b':{'user_id':8}})
    def test_scoped_fixture_only_and_no_identifiers_exported(self):
        for path in ('/api/spaces/0/call','/api/spaces/7/call?x','https://invalid.test'):
            with self.assertRaises(LabError):scope(path)
        claims=json.loads(decode_segment(self.w._grant(100).split('.')[1]))
        self.assertEqual(claims['video'],{'room':'space-7','roomAdmin':True})
        self.assertEqual(claims['exp'],115)
        def row(sid,muted=False):
            return {'state':'ACTIVE','identity':'user-42','tracks':[{'source':'MICROPHONE','sid':sid,'muted':muted},
                {'source':'SCREEN_SHARE_AUDIO','sid':'ignored','muted':False}]}
        first=self.w.summary([row('private-first'),{'identity':'other','tracks':[{}]}])
        self.assertEqual(first,{'a':(1,1,0,0),'b':(0,0,0,0)})
        self.assertEqual(self.w.summary([row('private-first',True)])['a'],(1,1,1,0))
        self.assertEqual(self.w.summary([row('private-new')])['a'],(1,1,0,1))
        self.assertNotIn('private',repr(first))
        with self.assertRaises(LabError):self.w.summary([row('x'),row('y')])
    def test_only_owned_mic_and_launched_process_amplitude(self):
        vol=lambda value:{'mono':{'value':value}}
        sources=[{'name':'mic','index':3,'mute':True,'volume':vol(32768)},{'name':'other','index':4,'volume':vol(1)}]
        out={'source':3,'volume':vol(65536),'properties':{'application.process.id':'52'}}
        self.assertEqual(private_source_levels(sources,[out,dict(out,source=4)],52),(1,50,100))
        self.assertEqual(private_source_levels(sources,[out],53),(1,50,-1))
        self.assertEqual(private_source_levels([],[],52),(-1,-1,-1))

class StrictRemoteCounterEvidence(unittest.TestCase):
    def test_only_bounded_numeric_tuple_for_expected_private_roles(self):
        from gui_mix_witness import validated_receiver_stats
        fields={'pub':1,'sub':1,'muted':0,'enabled':1,'same':1,'packets':55,'bytes':8300,'duration_ms':1100,'rms_ppm':172000,'concealed':0,'inserted':192,'removed':0,'emitted':52800}
        good={'a':dict(fields),'b':dict(fields)}
        self.assertEqual(validated_receiver_stats(good),good)
        for out in ({**good,'c':{}},{**good,'a':{**fields,'debug':'private'}},
                    {**good,'b':{**fields,'packets':-2}},{**good,'a':{**fields,'same':True}}):
            with self.assertRaises(LabError):validated_receiver_stats(out)

class IsolatedSingleTrackBandShape(unittest.TestCase):
    def test_only_bounded_numeric_summary_or_unknown_from_two_existing_receivers(self):
        from gui_mix_witness import validated_decoder_bands
        row=[700,600,0,0,10,358,1750]
        self.assertEqual(validated_decoder_bands({'a':row,'b':None}),{'a':row,'b':None})
        for d in ({'a':row},{'a':row,'b':row,'raw':[]},{'a':[0]*8,'b':None},
                  {'a':row[:-1]+[7000],'b':None},{'a':[True]+row[1:],'b':None}):
            with self.assertRaises(LabError):validated_decoder_bands(d)
