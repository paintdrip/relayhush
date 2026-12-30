"""Member installer acceptance must check ordinary interactive-only launch on actual data."""
import ast, copy, inspect, re, unittest
from pathlib import Path
import inspect_member_msi as msi
import build_verified_member_packages as member

class MsiReviewBoundary(unittest.TestCase):
    def setUp(self):
        self.launch=['LaunchClient','210','clientexe','']
        self.print_action=['WixUIPrintEula','65','WixUIWixca','PrintEula']
        self.p={'binary_streams':{},'custom_actions':[self.launch]}
        self.d={'properties':{'ProductName':'Relayhush','Manufacturer':'Relayhush','ProductVersion':'0.2.0','UpgradeCode':'{ac98289c-74c5-430d-9423-e55d033b0913}','ProductCode':'{c13d2f84-951a-5473-ab63-a9ced515d518}'},'directories':[['installFolder','LocalAppDataFolder','Relayhush Program']],'summary':{'template':'x64;1033','word_count':10,'page_count':500},'files':[['clientexe','relayhush-desktop.exe']],'actions':copy.deepcopy(self.p['custom_actions']),'media':[['#cab']],'tables':[],'binary_streams':{},'launch_controls':[['MemberFinish','Finish','DoAction','LaunchClient','MEMBER_LAUNCH = 1 AND NOT Installed']],'scheduled_custom_actions':[]}
        self.d['properties'].update({'MEMBER_BINARY_TERMS':'0','SecureCustomProperties':'MEMBER_BINARY_TERMS'})
        self.d['launch_conditions']=[['Installed OR MEMBER_BINARY_TERMS = "1"','read terms']]
        self.d['terms_events']=[['MemberWelcome','Install','[MEMBER_BINARY_TERMS]','1','1','1'],
                                ['MemberWelcome','Install','EndDialog','Return','1','2']]
        self.d['terms_control']={'label':'Agree & Install','body':msi.expected_terms(),'attributes':3,'default':'Cancel'}
        self.d['terms_sequence']={'InstallExecuteSequence':[['LaunchConditions','1','100']],'InstallUISequence':[]}
    def test_exact_input_and_unexpected_action_or_scheduling(self):
        msi.verify(self.d,self.p)
        for k,r in [('actions',['Other','51','OtherProperty','value']),('scheduled_custom_actions',['InstallUISequence','LaunchClient','1']),('launch_controls',['Other','Next','DoAction','LaunchClient','1'])]:
            d=copy.deepcopy(self.d);d[k].append(r)
            with self.subTest(k=k),self.assertRaises(ValueError):msi.verify(d,self.p)
        # Even two matching records may not reintroduce a vendor CustomAction or stream.
        forbidden=copy.deepcopy(self.p);forbidden['custom_actions'].append(self.print_action)
        d=copy.deepcopy(self.d);d['actions']=forbidden['custom_actions']
        with self.assertRaises(ValueError):msi.verify(d,forbidden)
        forbidden=copy.deepcopy(self.p);forbidden['binary_streams']={'WixUIWixca':{'size':1,'sha256':'a'*64}}
        d=copy.deepcopy(self.d);d['binary_streams']=forbidden['binary_streams']
        with self.assertRaises(ValueError):msi.verify(d,forbidden)
        d=copy.deepcopy(self.d);d['launch_controls']=[]
        with self.assertRaises(ValueError):msi.verify(d,self.p)
    def test_no_self_generated_marker_retcodes_substitution(self):
        root=Path(__file__).resolve().parents[1]
        flow=(root/'.github/workflows/native-media-final.yml').read_text()
        match=re.search(r"memberResult -match '([^']+)'",flow);self.assertIsNotNone(match)
        strings=[n.value for n in ast.walk(ast.parse(inspect.getsource(member.main))) if isinstance(n,ast.Constant) and isinstance(n.value,str) and n.value.startswith('MEMBER_WINDOWS_MSI_AND_PORTABLE_EXACT_LOCAL_PASS')]
        self.assertEqual(len(strings),1)
        self.assertRegex(strings[0],match.group(1))
