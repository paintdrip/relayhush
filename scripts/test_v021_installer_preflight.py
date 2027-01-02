"""Synthetic installer contracts only; no PE, MSI, ZIP or rights generated."""
import copy
import hashlib
from pathlib import Path
import unittest
import tempfile
import xml.etree.ElementTree as ET
import v021_installer_preflight as v
import inspect_member_msi as inspector


def pin(label):
    body=label.encode('ascii')
    return {'size':len(body),'sha256':hashlib.sha256(body).hexdigest()}

class V021Preflight(unittest.TestCase):
    def fixture(self):
        scope={'product_commit':v.P,'product_tree':v.PT,'harness_commit':'1'*40,'harness_tree':'2'*40,
               'run_id':'123','attempt':'1','ref':'refs/heads/example-synthetic-only','version':'0.2.1','cargo_lock_sha256':v.LOCK}
        held={'initial_inventory':pin('initial'),'material_manifest':pin('material'),'reference_record':pin('reference'),'final_record':pin('final'),
              'updated_inventory':pin('updated'),'native_review':pin('review'),'expected_graph':pin('graph'),'installer_toolchain_review':pin('tool'),
              'installer_approval':pin('approval'),'sdk_archive':pin('sdk')}
        exes={n:pin(n) for n in v.EXES}
        stage={**exes,'LICENSE':pin('license'),'BUILD-INFO.json':pin('build'),'PACKAGE-MANIFEST.json':pin('manifest'),'sbom-desktop.cdx.json':pin('desktop-sbom'),'sbom-server.cdx.json':pin('server-sbom'),'native-components.json':pin('component'),'WINDOWS-NATIVE-PREVIEW.md':pin('terms')}
        record={'kind':v.REVIEW_KIND,'scope':copy.deepcopy(scope),'held':{k:held[k] for k in v.RECORD_REFS},'executables':copy.deepcopy(exes),'stage':copy.deepcopy(stage)}
        approval={'kind':v.APPROVAL_KIND,'scope':copy.deepcopy(scope),'held':{k:held[k] for k in v.APPROVAL_REFS},'executables':copy.deepcopy(exes),'stage':copy.deepcopy(stage),'wix_lock_sha256':v.WIX_LOCK,'icon_sha256':v.ICON['sha256']}
        tool={'wix_toolchain_lock_sha256':v.WIX_LOCK,'binary_streams':{},'custom_actions':[['LaunchClient','210','clientexe','']],'rights_proof':{'path':'proofs/wix-rights.txt',**pin('rights')}}
        return scope,held,exes,stage,record,approval,tool
    def test_exact_v021_scope_relationships_are_non_authorizing(self):
        inputs=self.fixture();result=v.check_relationships(*inputs)
        self.assertFalse(result.release_clearance)
        self.assertFalse(result.package_authorized)
        for label in ('version','product_commit','harness_commit','run_id','ref','attempt'):
            bad=copy.deepcopy(inputs);bad[4]['scope'][label]='wrong'
            with self.assertRaises(ValueError):v.check_relationships(*bad)
        for version in ('0.2.0','0.2.2'):
            bad=copy.deepcopy(inputs);bad[0]['version']=version
            with self.assertRaises(ValueError):v.check_relationships(*bad)
        for index,key in ((1,'final_record'),(2,'relayhush-desktop.exe'),(3,'LICENSE'),(5,'kind'),(6,'binary_streams')):
            bad=copy.deepcopy(inputs);bad[index][key]=None
            with self.assertRaises((ValueError,TypeError)):v.check_relationships(*bad)
        bad=copy.deepcopy(inputs);bad[5]['kind']='relayhush-native-installer-review-v1'
        with self.assertRaises(ValueError):v.check_relationships(*bad)
        with self.assertRaisesRegex(ValueError,'AUTHENTICATED_V021'):v.require_actual_installer_admission(result)
        # Even if the three relationship envelopes agree, a foreign executable
        # or unrelated root file is never a permissible reviewed stage name.
        for name in ('unexpected.exe','third-party/native/hidden.dll','unrelated.txt'):
            bad=copy.deepcopy(inputs);bad[3][name]=pin('foreign')
            bad[4]['stage']=copy.deepcopy(bad[3]);bad[5]['stage']=copy.deepcopy(bad[3])
            with self.assertRaises(ValueError):v.check_relationships(*bad)
    def test_actual_held_files_stage_and_wix_rights_rechecked_without_writing_assets(self):
        _,held,_,stage,_,_,tool=self.fixture()
        with tempfile.TemporaryDirectory() as d:
            root=Path(d).resolve();stage_root=root/'stage';stage_root.mkdir();support=root/'support';(support/'proofs').mkdir(parents=True)
            paths={};expected={};actual_stage={}
            # Inert text sentinels only, not executables or a build.
            for name in sorted(held):
                path=root/(name+'.fixture.txt');path.write_bytes(name.encode('ascii'));paths[name]=path;expected[name]=v.file_record(path)
            for name in sorted(stage):
                path=stage_root/name;path.write_bytes(name.encode('ascii'));actual_stage[name]=v.file_record(path)
            rights=support/tool['rights_proof']['path'];rights.write_bytes(b'rights')
            v.check_held_bytes(paths,expected,stage_root,actual_stage,support,tool)
            for path in (paths['final_record'],paths['installer_approval'],paths['sdk_archive'],stage_root/'relayhush-desktop.exe',rights):
                raw=path.read_bytes();path.write_bytes(b'X'+raw[1:]);self.assertEqual(path.stat().st_size,len(raw))
                with self.assertRaises(ValueError):v.check_held_bytes(paths,expected,stage_root,actual_stage,support,tool)
                path.write_bytes(raw)
            (stage_root/'unexpected.txt').write_bytes(b'extra')
            with self.assertRaises(ValueError):v.check_held_bytes(paths,expected,stage_root,actual_stage,support,tool)
            self.assertFalse(any(root.glob('*.msi')) or any(root.glob('*.zip')))
    def test_three_updater_asset_names_and_checksums(self):
        checks=v.checksum_manifest({name:pin(name) for name in v.CLIENT_ASSETS})
        self.assertEqual(len(checks.splitlines()),2)
        self.assertIn(b'  relayhush-0.2.1-windows-x64-client.msi',checks)
        self.assertIn(b'  relayhush-0.2.1-windows-x64-client.zip',checks)
        self.assertEqual(v.UPDATER_ASSETS,set(v.CLIENT_ASSETS)|{'SHA256SUMS.txt'})
        with self.assertRaises(ValueError):v.checksum_manifest({'relayhush-0.2.0-windows-x64-client.msi':pin('old')})
    def test_real_render_source_and_exact_icon_metadata(self):
        module=v.package_module();root=Path(__file__).resolve().parents[1]
        text=module.render_wix(root,['relayhush-desktop.exe'],'0.2.1','native');xml=ET.fromstring(text)
        ns={'w':module.NS};prod=xml.find('w:Product',ns);self.assertEqual(prod.attrib['Id'],v.PRODUCT_CODE.strip('{}'))
        self.assertEqual(prod.find('w:Package',ns).attrib['InstallScope'],'perUser')
        self.assertEqual(prod.find('w:Package',ns).attrib['InstallPrivileges'],'limited')
        self.assertEqual(prod.find('w:Icon',ns).attrib['Id'],'Relayhush.ico')
        self.assertEqual(module.sha(Path(prod.find('w:Icon',ns).attrib['SourceFile'])),v.ICON['sha256'])
        self.assertEqual(module.sha(root/'tools/windows-installer/wix-toolchain-lock.json'),v.WIX_LOCK)
    def test_v021_icon_is_exact_author_stream_not_binary_or_generic_allow(self):
        data={'properties':{'ProductName':'Relayhush','Manufacturer':'Relayhush','ProductVersion':'0.2.1','UpgradeCode':v.UPGRADE_CODE,'ProductCode':v.PRODUCT_CODE,'ARPPRODUCTICON':'Relayhush.ico','MEMBER_BINARY_TERMS':'0','SecureCustomProperties':'MEMBER_BINARY_TERMS'},
              'summary':{'template':'x64;1033','word_count':10,'page_count':500},'directories':[['installFolder','LocalAppDataFolder','Relayhush Program']],
              'files':[['clientexe','relayhush-desktop.exe']],'binary_streams':{},'actions':[['LaunchClient','210','clientexe','']],
              'scheduled_custom_actions':[],'launch_controls':[['MemberFinish','Finish','DoAction','LaunchClient','MEMBER_LAUNCH = 1 AND NOT Installed']],
              'media':[['#cab1.cab']],'tables':['Icon'],'icon_streams':{'Relayhush.ico':dict(v.ICON)},
              'launch_conditions':[['Installed OR MEMBER_BINARY_TERMS = "1"','terms']],
              'terms_events':[['MemberWelcome','Install','[MEMBER_BINARY_TERMS]','1','1','1'],['MemberWelcome','Install','EndDialog','Return','1','2']],
              'terms_control':{'label':'Agree & Install','body':inspector.expected_terms(),'default':'Cancel'},
              'terms_sequence':{'InstallExecuteSequence':[['LaunchConditions','1','100']],'InstallUISequence':[]}}
        proof={'binary_streams':{},'custom_actions':[['LaunchClient','210','clientexe','']]}
        inspector.verify_v021(data,proof)
        for field,value in (('icon_streams',{}),('icon_streams',{'Relayhush.ico':{**v.ICON,'sha256':'0'*64}}),('icon_streams',{'Relayhush.ico':v.ICON,'Other':v.ICON}),('tables',[]),('binary_streams',{'Foreign':v.ICON}),('launch_conditions',[])):
            bad=copy.deepcopy(data);bad[field]=value
            with self.assertRaises(ValueError):inspector.verify_v021(bad,proof)
        for field,value in (('ProductVersion','0.2.0'),('ProductVersion','0.2.2'),('ProductCode','{c13d2f84-951a-5473-ab63-a9ced515d518}'),('ALLUSERS','1'),('ARPPRODUCTICON','Other')):
            bad=copy.deepcopy(data);bad['properties'][field]=value
            with self.assertRaises(ValueError):inspector.verify_v021(bad,proof)
        old=copy.deepcopy(data);old['properties'].update({'ProductVersion':'0.2.0','ProductCode':'{c13d2f84-951a-5473-ab63-a9ced515d518}'})
        with self.assertRaises(ValueError):inspector.verify(old,proof)
    def test_no_admin_or_1625_is_not_success(self):
        self.assertEqual(v.standard_msi_claim(1625,standard_token=True,exact_smoke=False),'blocked-by-policy-1625')
        self.assertEqual(v.standard_msi_claim(0,standard_token=False,exact_smoke=True),'hosted-runner-only')
        self.assertEqual(v.standard_msi_claim(0,standard_token=True,exact_smoke=False),'unverified')
        self.assertEqual(v.standard_msi_claim(0,standard_token=True,exact_smoke=True),'actual-standard-user-msi-passed')

if __name__=='__main__':unittest.main()
