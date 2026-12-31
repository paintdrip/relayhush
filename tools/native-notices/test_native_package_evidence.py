import hashlib,json,tempfile,unittest,zipfile
from pathlib import Path
from html import escape
import native_package_evidence as gate

class EvidenceTests(unittest.TestCase):
    def test_exact_canonical_stage_guide_exists_and_is_binary_only(self):
        guide=Path(__file__).resolve().parents[2]/'docs/WINDOWS-NATIVE-PREVIEW.md'
        self.assertIn('WINDOWS-NATIVE-PREVIEW.md',gate.ROOT_TEXT)
        self.assertTrue(guide.is_file(),'exact root document required by prepare_private_stage is missing')
        raw=gate.checked_text(guide.read_bytes())
        self.assertIn(b'<!-- binary-terms:start -->',raw)
        self.assertIn(b'<!-- binary-terms:end -->',raw)
        self.assertIn(b'2026-12-30/1',raw)
        self.assertIn(b'MIT',raw)

    def test_verified_gn_path_bound_to_exact_regular_file_and_digest(self):
        with tempfile.TemporaryDirectory() as td:
            # Windows runner TEMP may be an 8.3 alias; the production caller
            # supplies a canonical absolute root. Preserve rejection of alias paths.
            root=Path(td).resolve();evidence=root/'evidence';evidence.mkdir();gn=evidence/'gn-default.json';gn.write_text('{"//:default":{}}')
            record=gate.file_record(gn)
            self.assertEqual(gate.verified_gn_path(evidence,gn,record),gn)
            self.assertEqual(gate.gn_repeat_args(evidence,gn,{'gn-json':record}),['--gn-json',gn])
            with self.assertRaisesRegex(ValueError,'closure not verified'):gate.gn_repeat_args(evidence,gn,{})
            alternate=root/'substitute.json';alternate.write_bytes(gn.read_bytes())
            with self.assertRaisesRegex(ValueError,'exact build evidence path'):gate.verified_gn_path(evidence,alternate,record)
            gn.write_text('{"//:default":{"deps":[]}}')
            with self.assertRaisesRegex(ValueError,'changed after independent'):gate.verified_gn_path(evidence,gn,record)
    def test_ordinary_diagnostic_classifies_exclusively_exact_r2_reference_deltas(self):
        ref=gate.read_json(gate.REFERENCE)
        blockers=['production GN graph differs from observed exact reference: '+k for k in sorted(ref['observed_graphs'])]+['generated SDK notice component set changed; review actual new graph (no silent allowance)','generated LICENSE actual bytes changed versus observed pinned run']
        actual={'hard_blockers':blockers[:], 'actual_graphs':{'gn_default_deps.stdout':{'sha256':'625420d0997c03265dd547b8a0e7e3aed03a69f4ed1a7a9036bfb2f52587c6e7','targets':1237},'gn_webrtc_deps.stdout':{'sha256':'15e8561642f6096894eab639160d98b3fe96fd166f5165657b7c7ecb05877738','targets':1236}},'generated_notice_headings':sorted(gate.headings(ref)-{'g722'}),'active_third_party_targets':['libvpx','opus','libc++'],'native_notices':[{'component':'webrtc','source':'generated-by-pinned-upstream-build','sha256':'02b3ab82192277d4f05725e6173badea7928c5f669a0b84d16d1557bee52cd10','size':104358}]}
        source_index={'labels':['//:default','//third_party/libvpx:libvpx'],'sources':[{'path':'third_party/libvpx/source.cc'},{'path':'third_party/libc++/include/header'}]}
        result=gate.ordinary_reference_diagnostics(ref,actual,source_index)
        self.assertTrue(result['only_expected_reference_deltas']);self.assertEqual(len(result['expected']),4);self.assertEqual(result['unexpected'],[])
        self.assertEqual(actual['hard_blockers'],blockers) # never waive actual final blockers
        for extra in ('unclassified active GN third_party targets (including generator-skipped/build-only candidates): zzz','native generated LICENSE differs from independently mapped original legal contents','missing/nonregular: private_path.cc'):
            with self.subTest(extra=extra):
                result=gate.ordinary_reference_diagnostics(ref,{**actual,'hard_blockers':blockers+[extra]},source_index)
                self.assertFalse(result['only_expected_reference_deltas']);self.assertEqual(result['unexpected'],[gate.sha_bytes(extra.encode())])
        for invalid in ({**actual,'hard_blockers':blockers[:-1]},{**actual,'hard_blockers':blockers+[blockers[0]]},{**actual,'actual_graphs':{}},{**actual,'generated_notice_headings':actual['generated_notice_headings']+['foo']},{**actual,'native_notices':[]},{**actual,'active_third_party_targets':['g722']},{**actual,'active_third_party_targets':['libc++abi']},{**actual,'generated_notice_headings':actual['generated_notice_headings']+['libc++abi']}):
            with self.subTest(invalid=invalid):self.assertFalse(gate.ordinary_reference_diagnostics(ref,invalid,source_index)['only_expected_reference_deltas'])
        for invalid in ({**source_index,'labels':['//modules/audio_coding/codecs/g722:codec']},{**source_index,'sources':[{'path':'third_party/g722/codec.c'}]},{'labels':[],'sources':[]}):
            self.assertFalse(gate.ordinary_reference_diagnostics(ref,actual,invalid)['only_expected_reference_deltas'])
    def test_emission_checks_host_before_creating_output(self):
        from unittest.mock import patch
        # Clearing the process environment drops empty Git configuration
        # values on Windows even after patch.dict restores the mapping.
        with tempfile.TemporaryDirectory() as td,patch.object(gate.os,'environ',{}):
            root=Path(td);out=root/'out'
            with self.assertRaisesRegex(ValueError,'hosted runner'):gate.collect(root/'source',root/'build',out,root/'missing.json',emit=True)
            self.assertFalse(out.exists())
    def test_reference_observed(self):
        ref=gate.read_json(gate.REFERENCE)
        self.assertEqual(len(gate.headings(ref)),24)
        self.assertIn('libc++',gate.headings(ref))
        self.assertEqual([(x['path'],x['sha256']) for x in ref['components']['libc++']['files']], [('LICENSE.TXT','539dd7aed86e8a4f12cbdd0e6c50c189c7d74847e4fecc64ce2c6ee3a01da38b'),('CREDITS.TXT','054e099bf5954c8821b880f5751d2fbf221bf43cf7c57ac1c2c5ff6263d6d9c3'),('libc++/README.chromium','94b83e180a70242bed69838b476eaee19e8c3b589d799a20a016869cc987a93c')])
        self.assertIn('g722',gate.headings(ref))
        self.assertEqual(sum(len(x['files']) for x in ref['components'].values()),48)
        self.assertIn('UNRESOLVED',ref['components']['g722']['terms'])
    def test_generated_matches_actual_primary_not_heading_alone(self):
        raw=b'copyright & grant\r\n'
        self.assertEqual(gate.render_generated({'component':[raw]}),'# component\n```\n'+escape('copyright & grant\n')+'\n```\n\n')
        self.assertEqual(gate.notice_headings(gate.render_generated({'webrtc':[raw],'component':[raw]})),['webrtc','component'])
        for invalid in ['# component\n# component\n','no headings','## not-heading\n']:
            with self.assertRaises(ValueError):gate.notice_headings(invalid)
    def test_plus_heading_is_visible_and_unknown_plus_stays_blocking(self):
        primary={'webrtc':[b'first\n'],'libc++':[b'libc license\n'],'libc++abi':[b'other component\n']}
        self.assertEqual(gate.notice_headings(gate.render_generated(primary)),['webrtc','libc++','libc++abi'])
        self.assertNotIn('libc++abi',gate.headings(gate.read_json(gate.REFERENCE)))
        with self.assertRaises(ValueError):gate.notice_headings('# libc++\n# libc++\n')
        self.assertEqual(gate.gn_inventory({'//:default':{'deps':['//third_party/libc++:headers'],'sources':[]},'//third_party/libc++:headers':{'deps':[],'sources':['//third_party/libc++/src/include/vector']}})[2],{'libc++'})
        self.assertEqual(gate.safe_relative('third-party/native/libc++/webrtc/third_party/libc++/src/CREDITS.TXT').name,'CREDITS.TXT')
    def test_exact_libcxx_disposition_scope_cannot_drop_or_invent_component(self):
        actual={'generated_notice_headings':['webrtc','libc++'],'additional_notice_review_required':['third_party/libc++/src/NOTICE']}
        names=['webrtc','libc++','livekit-build-wrapper','msvc-llvm-static-runtime','source-adjacent:third_party/libc++/src/NOTICE']
        rows={name:{'relationship':'build-only','license':'fixture permissive terms only','obligations':'fixture only'} for name in names}
        self.assertEqual(gate.public_component_dispositions(actual,rows),rows)
        for invalid in ({k:v for k,v in rows.items() if k!='libc++'},{**rows,'libc++abi':rows['libc++']},{**rows,'libc++':{**rows['libc++'],'relationship':'unresolved-pending-actual-relationship-review'}}):
            with self.assertRaises(ValueError):gate.public_component_dispositions(actual,invalid)
    def test_gn_never_infer_absent_by_heading(self):
        obj={'//:default':{'deps':['//third_party/libvpx:libvpx','//third_party/unreviewed:lib'],'sources':[]},'//third_party/libvpx:libvpx':{'deps':[],'sources':['//third_party/libvpx/codec.c']},'//third_party/unreviewed:lib':{'deps':[],'sources':['//third_party/unreviewed/src.cpp']}}
        labels,sources,components=gate.gn_inventory(obj)
        self.assertEqual(components,{'libvpx','unreviewed'}); self.assertIn('//third_party/unreviewed/src.cpp',sources)
        for invalid in [{'//:default':{'deps':['//missing:target'],'sources':[]}}, {'//:default':{'deps':[],'sources':['//../escape.c']}}]:
            with self.assertRaises(ValueError):gate.gn_inventory(invalid)
    def test_no_arbitrary_native_pack_file(self):
        for name in ['../evil','a\\b','tools/sdk.lib','third-party/webrtc/NOTICE.dll','third-party/XX/evil.zip','GH.EXE','third-party/CON.txt','third-party/a/../LICENSE','third-party/a/notice.txt:stream','third-party/a/.hidden']:
            with self.subTest(name=name),self.assertRaises(ValueError):gate.package_path(name)
        for name in ['relayhush-desktop.exe','relayhush-server.exe','third-party/native/webrtc/PATENTS','third-party/rust/abi-1.0.0/LICENSE-APACHE','native-components.json','sbom-desktop.cdx.json']:
            gate.package_path(name)
        for data in [b'MZ\x00\x01',b'notice\nPK\x03\x04\x00',b'\x7fELF',b'license\x00']:
            with self.assertRaises(ValueError):gate.checked_text(data)
    def test_no_green_from_template_or_diagnostic_blockers(self):
        for review in [{},{'status':'independently-reviewed-exact-candidate'}]:
            with self.assertRaises(ValueError):gate.verify_review({'hard_blockers':['unreviewed'],'review_decisions':[]},review,{},'a'*64)
    def test_private_stage_fixture_and_swapped_bytes(self):
        # Synthetic PE-shaped test fixture only, not a built or releasable app.
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)/'stage';root.mkdir();out=Path(td)/'diagnostic.zip'
            pe=bytearray(88);pe[:2]=b'MZ';pe[60:64]=(64).to_bytes(4,'little');pe[64:70]=b'PE\x00\x00\x64\x86'
            for name in gate.EXES|gate.ROOT_TEXT:(root/name).write_bytes(bytes(pe)+name.encode() if name in gate.EXES else b'fixture notice text')
            record={name:gate.file_record(root/name) for name in gate.EXES|gate.ROOT_TEXT}
            gate.verify_pack(root,record,out)
            with zipfile.ZipFile(out) as z:self.assertEqual(set(z.namelist()),set(record))
            (root/'relayhush-desktop.exe').write_bytes(bytes(pe)+b'swapped')
            with self.assertRaises(ValueError):gate.verify_pack(root,record)
            (root/'relayhush-desktop.exe').write_bytes(bytes(pe)+b'relayhush-desktop.exe')
            (root/'gh.exe').write_bytes(bytes(pe)+b'not permitted')
            with self.assertRaises(ValueError):gate.verify_pack(root,record)
    def test_prospective_renderer_is_not_final_expected(self):
        from derive_renderer_model import derive,HERE
        model=derive(HERE/'renderer-prospective-graph-delta.json')
        self.assertEqual(len(model['packages']),342)
        self.assertEqual(len(model['workspace']),7)
        self.assertNotIn('from_variants',{r['name'] for r in model['packages']})
        self.assertIn('snap',{r['name'] for r in model['packages']})
        with self.assertRaisesRegex(ValueError,'no independently'):derive(HERE/'renderer-prospective-graph-delta.json',require_final=True)
    def test_runtime_alias_observation_does_not_infer_paths(self):
        text=' 0001:01234567 symbol 12345678 f i libcmt:malloc.obj\n 0001:01234568 symbol 12345679 f clang_rt.builtins-x86_64.lib:foo.obj\n 0001:01234569 symbol 12345680 f userlib:bad.obj\n'
        self.assertEqual(gate.runtime_map_objects(text),[{'library_alias':'clang_rt.builtins-x86_64.lib','member':'foo.obj'},{'library_alias':'libcmt','member':'malloc.obj'}])
    def test_original_and_embedded_notices_cannot_shadow_one_another(self):
        leaf='fonts/emoji-icon-font-mit-license.txt';digest='b9d2c1d909aa149996fd4c91dcb92b2362a04431640c1d200959da94caf8cde1'
        def row(name='epaint_default_fonts',b=digest):return {'name':name,'version':'0.31.1','archive_notices':{leaf:digest},'embedded_notices':{leaf:b}}
        self.assertEqual(gate.crate_notice_files(row()),{leaf:digest})
        for payload in [row(b='0'*64),row(name='another')]:
            with self.assertRaises(ValueError):gate.crate_notice_files(payload)
    def test_prepare_stage_refuses_unreviewed_actual_blockers_before_copy(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);inventory=root/'inventory.json';inventory.write_text(json.dumps({'hard_blockers':['no exact runtime proof']}));stage=root/'never-created'
            with self.assertRaisesRegex(ValueError,'hard source/graph/runtime'):gate.prepare_private_stage(root/'source',root/'build',inventory,root/'missing.json',stage)
            self.assertFalse(stage.exists())
    def test_renderer_legal_path_without_extension(self):
        gate.package_path('third-party/rust/gpu-alloc-0.6.2/upstream/commit/license/MIT')
        with self.assertRaises(ValueError):gate.package_path('third-party/rust/gpu-alloc-0.6.2/upstream/commit/license/unreviewed')
    def test_narrow_independent_native_reference_delta_only(self):
        import copy
        base=gate.read_json(gate.REFERENCE);names=sorted(gate.headings(base)-{'g722'});source='a'*40;exes={n:{'sha256':'b'*64,'size':999} for n in gate.EXES};sdk={'sha256':'c'*64,'size':9999};graphs={n:{'sha256':'d'*64,'targets':row['targets']-3} for n,row in base['observed_graphs'].items()};notes=[{'path':'third-party/native/webrtc/LICENSE','sha256':'e'*64}]
        prior={'status':'DIAGNOSTIC-NOT-APPROVED','checkout':source,'hosted_run':{'run_id':'123','run_attempt':'1'},'actual_graphs':graphs,'generated_notice_headings':names,'gn_target_source_inventory_sha256':'f'*64,'native_notices':notes,'executables':exes,'evidence':{'sdk/LICENSE.md':{'sha256':'1'*64},'sdk/lib/webrtc.lib':sdk}}
        delta={'schema':1,'status':'independently-reviewed-native-reference-delta','reviewer':'synthetic fixture only','review_record':'synthetic test ref, not approval','source_commit':source,'run_id':'123','run_attempt':'1','initial_inventory_sha256':'2'*64,'base_reference_sha256':gate.sha_file(gate.REFERENCE),'removed_components':['g722'],'no_g722_patch_sha256':gate.NO_G722_PATCH_SHA,'graphs':graphs,'generated_notice_headings':names,'generated_license_sha256':'1'*64,'gn_target_source_inventory_sha256':'f'*64,'native_notices_canonical_sha256':gate.canonical_json_sha(notes),'sdk_archive':sdk,'executables':exes}
        kwargs={'delta_sha':'3'*64,'prior_sha':'2'*64,'record_commit':'4'*40,'source_commit':source,'run_id':'123','run_attempt':'1','patch_sha':gate.NO_G722_PATCH_SHA}
        result=gate.independent_native_reference(base,delta,prior,**kwargs)
        self.assertEqual(gate.headings(result),set(names));self.assertIn('g722',base['components']);self.assertEqual(result['components']['opus'],base['components']['opus']);self.assertEqual(result['components']['libc++'],base['components']['libc++'])
        for field,value in [('removed_components',['g722','opus']),('generated_notice_headings',names+['new-codec']),('generated_notice_headings',names+['libc++abi']),('generated_notice_headings',[n for n in names if n!='libc++']),('run_id','999'),('initial_inventory_sha256','8'*64),('sdk_archive',{'sha256':'8'*64,'size':9999}),('gn_target_source_inventory_sha256','8'*64),('executables',{'relayhush-desktop.exe':{'sha256':'8'*64,'size':999}}),('unexpected_bypass',True)]:
            altered=copy.deepcopy(delta);altered[field]=value
            with self.subTest(field=field),self.assertRaises(ValueError):gate.independent_native_reference(base,altered,prior,**kwargs)
        with self.assertRaises(ValueError):gate.independent_native_reference(base,delta,prior,**{**kwargs,'patch_sha':'8'*64})
    def test_derivation_rejects_wrong_lock(self):
        from derive_expected_graph import derive
        expected=derive();self.assertEqual(len(expected['packages']),313)
        self.assertIn('query-only',expected['scope'])
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/'Cargo.lock').write_bytes(b'wrong graph')
            with self.assertRaises(ValueError):derive(p)
    def test_duplicate_json_and_artifacts(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'bad.json';p.write_text('{"a":1,"a":2}')
            with self.assertRaises(ValueError):gate.read_json(p)
            p.write_text(json.dumps({'reason':'compiler-artifact','package_id':'registry+https://github.com/rust-lang/crates.io-index#demo@1.2.3','target':{'kind':['lib']},'features':[]})+'\n')
            self.assertEqual(gate.compiler_artifact_inventory(p)['registry_ids'],['demo@1.2.3'])
            p.write_text(json.dumps({'reason':'compiler-artifact','package_id':'git+https://evil#demo@1.0.0','target':{'kind':['lib']}}))
            with self.assertRaises(ValueError):gate.compiler_artifact_inventory(p)

if __name__=='__main__':unittest.main()
