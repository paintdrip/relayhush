import json,tempfile,unittest
from pathlib import Path
from final_native_review_rendezvous import *

class RendezvousContractTests(unittest.TestCase):
    def test_projected_gn_data_and_source_index_are_both_bound(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve()
            graph=root/'gn-default.json'
            index=root/'gn-target-source-inventory.json'
            graph.write_bytes(b'{"//:default":{"type":"group"}}')
            index.write_bytes(json_bytes({'labels':['//:default'],'sources':[
                {'path':'fixture.cc','generated':True,'sha256':'a'*64}]}))
            inv={'gn_target_source_inventory_sha256':sha(index)}
            records={'gn-json':file_record(graph)}
            self.assertEqual(verified_gn_rows(root,root,records,inv)['targets'][0]['label'],'//:default')
            with self.assertRaises(RendezvousError):verified_gn_rows(root,root,{},inv)
            index.write_bytes(index.read_bytes().replace(b'fixture',b'changed'))
            with self.assertRaises(RendezvousError):verified_gn_rows(root,root,records,inv)
            index.write_bytes(b'{"labels":[],"sources":[]}')
            with self.assertRaises(RendezvousError):
                verified_gn_rows(root,root,records,{'gn_target_source_inventory_sha256':sha(index)})

    def test_full_size_gn_and_archive_projection_inert_stress(self):
        import probe_full_rights_material as rehearsal
        with tempfile.TemporaryDirectory() as td:
            gn=rehearsal.scale_gn(Path(td).resolve()/'gn');archive=rehearsal.scale_archive()
            index=read_json(Path(td).resolve()/'gn'/'gn-target-source-inventory.json')
            self.assertEqual(len(index['labels']),1238)
            self.assertNotIn('inert_scale_padding',index['targets']['//:default'])
            self.assertEqual((len(gn['targets']),len(gn['sources']),len(archive['rows']),archive['redacted_count']),(1238,6349,2966,0))
            self.assertLess(len(json_bytes({'gn':gn,'archive':archive})),MAX_JSON)
    def test_exact_large_independent_gn_input_preserves_public_output_cap(self):
        with tempfile.TemporaryDirectory() as td:
            evidence=Path(td).resolve();path=evidence/'gn-default.json'
            # Exact actual r3 payload size, using only inert legal JSON text.
            raw=b'{"//:default":{"type":"group","deps":[],"sources":[],"comment":"'+b'x'*(17963072-len(b'{"//:default":{"type":"group","deps":[],"sources":[],"comment":"')-3)+b'"}}'
            self.assertEqual(len(raw),17963072);path.write_bytes(raw);pin=file_record(path)
            with self.assertRaises(RendezvousError):read_json(path)
            self.assertEqual(read_verified_gn_input(evidence,{'gn-json':pin})['//:default']['type'],'group')
            with self.assertRaises(RendezvousError):read_verified_gn_input(evidence,{'gn-json':{**pin,'sha256':'f'*64}})
            with self.assertRaises(RendezvousError):read_verified_gn_input(evidence,{})
            self.assertEqual(MAX_JSON,16*1024*1024)
            with self.assertRaises(RendezvousError):read_verified_gn_input(evidence,{'gn-json':{'size':MAX_GN_INPUT+1,'sha256':'a'*64}})
    def test_libcxx_public_factual_notice_paths_and_gn_are_exact(self):
        name='third-party/native/libc++/webrtc/third_party/libc++/src/CREDITS.TXT'
        row={'component':'libc++','path':name,'sha256':'a'*64,'size':4124,'revision':'5abc7f839700f0f17338434e1c1c6a8c87c00c11','checkout':'third_party/libc++/src','root':'webrtc','generator_primary':False,'source':'https://chromium.googlesource.com/external/github.com/llvm/llvm-project/libcxx.git'}
        self.assertEqual(native_notices([row]),[row]);self.assertEqual(token('//third_party/libc++:headers',GN),'//third_party/libc++:headers')
        for bad in ('third-party/native/libc++/../CREDITS.TXT','third-party/native/libc++/private\\CREDITS.TXT','C:/private/CREDITS.TXT'):
            with self.assertRaises(RendezvousError):native_notices([{**row,'path':bad}])
    def test_public_runtime_witness_binds_distinct_rsp_search_and_archive_member_counts(self):
        pin={'size':10,'sha256':'a'*64}
        lib={'root':'msvc','relative_path':'lib/x64/libcmt.lib','name':'libcmt.lib',**pin}
        binding={'alias':'libcmt','input':lib,'members':['foo.obj'],
                 'archive_membership':{'index':0,'member_count':2,'matched_member_count':1,'raw_listing':pin,'duplicate_groups':[]}}
        value={'selected_installed_libraries':[lib],'map_runtime_alias_bindings':[binding],
               'unclassified_library_input_count':0,'input_path_count':3,'raw_rsp':pin,'raw_verbose':pin,
               'rsp_input_path_count':1,'verbose_search_count':2,'verbose_search_unique_count':1}
        self.assertEqual(observed_link_inputs({'desktop':value,'server':value}),{'desktop':value,'server':value})
        for corrupted in ({**value,'verbose_search_count':1},{**value,'verbose_search_unique_count':3},
                          {**value,'map_runtime_alias_bindings':[{**binding,'archive_membership':{**binding['archive_membership'],'matched_member_count':2}}]}):
            with self.assertRaises(RendezvousError):observed_link_inputs({'desktop':corrupted,'server':value})

    def test_public_duplicate_archive_group_factual_projection_has_all_candidates(self):
        from test_msvc_archive_identity import duplicate_archive
        import msvc_archive_identity as identity
        raw=duplicate_archive(b'first bytes',b'second bytes')
        map_text='0001:00000000 first 0000000000000000 f libcmt:duplicate.obj\n0001:00000001 second 0000000000000001 f libcmt:duplicate.obj'
        group=identity.duplicate_group(raw,['duplicate.obj']*2,'libcmt','duplicate.obj',map_text)
        self.assertEqual(observed_duplicate_group(group,['duplicate.obj'],2),group)
        for changed in ({**group,'resolution':'identical-object-bytes'},
                        {**group,'selected_archive_indices':[0]},
                        {**group,'candidates':group['candidates'][:1]}):
            with self.assertRaises(RendezvousError):observed_duplicate_group(changed,['duplicate.obj'],2)

    def public_fixture(self):
        pin={'size':10,'sha256':'a'*64}
        candidate={'repository':REPO,'ref':builder.FINAL_REF,'commit':'1'*40,'tree':'2'*40,'run_id':'123','attempt':'1','cargo_lock_sha256':'b'*64,'product_version':'0.2.0','feature_args':builder.FINAL_FEATURE_ARGS}
        return {'candidate':candidate,'inventory_sha256':'c'*64,'candidate_executables':{'relayhush-desktop.exe':pin,'relayhush-server.exe':pin},'private_stage_manifest':{'relayhush-desktop.exe':pin,'relayhush-server.exe':pin,'PACKAGE-MANIFEST.json':pin},'hard_blocker_count':0,'runtime':{'status':'actual-exact-candidate-passed'}}
    def test_exact_record_rejects_replay_changed_hashes_stage_runtime_unknown_fields(self):
        p=self.public_fixture();q={'schema':1,'status':'independent-review-submitted','candidate':p['candidate'],'public_evidence_sha256':'d'*64,'inventory_sha256':p['inventory_sha256'],'candidate_executables':p['candidate_executables'],'package_manifest':p['private_stage_manifest'],'files':{x:{'size':10,'sha256':'a'*64} for x in CORE_REVIEW_FILES}}
        self.assertEqual(validate_review_record(q,p),q)
        for key,value in [('candidate',dict(p['candidate'],run_id='124')),('inventory_sha256','e'*64),('candidate_executables',{}),('package_manifest',{}),('files',dict(q['files'],**{'../../x.json':{'size':10,'sha256':'a'*64}})),('magic_approval',True)]:
            with self.assertRaises((RendezvousError,KeyError)):validate_review_record(dict(q,**{key:value}),p)
        with self.assertRaises(RendezvousError):validate_review_record(q,dict(p,hard_blocker_count=1))
        with self.assertRaises(RendezvousError):validate_review_record(q,dict(p,runtime={'status':'partial-not-approved'}))
        with self.assertRaises(RendezvousError):validate_review_record(dict(q,files=dict(q['files'],**{'proofs/install.exe':{'size':10,'sha256':'a'*64}})),p)
        with self.assertRaises(RendezvousError):validate_review_record(dict(q,files={k:v for k,v in q['files'].items() if k!='proofs/approved-native-installer.json'}),p)
    def test_native_reference_delta_only_factual_exact_no_g722(self):
        p=self.public_fixture();pin={'size':10,'sha256':'a'*64}
        p.update(raw_evidence_records={'sdk/lib/webrtc.lib':pin},native_reference={'base_reference_sha256':'b'*64,'generated_license_sha256':'c'*64,'gn_target_source_inventory_sha256':'d'*64,'native_notices_canonical_sha256':'e'*64},graphs={'gn_webrtc_deps.stdout':{'sha256':'f'*64,'targets':100},'gn_default_deps.stdout':{'sha256':'1'*64,'targets':200}},native_notice_headings=['webrtc','opus','libvpx'])
        delta={'schema':1,'status':'independently-reviewed-native-reference-delta','reviewer':'independent reviewer','review_record':'review-id','source_commit':p['candidate']['commit'],'run_id':p['candidate']['run_id'],'run_attempt':p['candidate']['attempt'],'initial_inventory_sha256':p['inventory_sha256'],'removed_components':['g722'],'no_g722_patch_sha256':builder.G722_PATCH_SHA,'graphs':p['graphs'],'generated_notice_headings':p['native_notice_headings'],'sdk_archive':pin,'executables':p['candidate_executables'],**p['native_reference']}
        self.assertEqual(validate_reference_delta(delta,p),delta)
        outer={'schema':2,'status':'independent-native-reference-and-toolchain-submitted','candidate':p['candidate'],'public_evidence_sha256':'2'*64,'review_material_manifest_sha256':'3'*64,'initial_inventory_sha256':p['inventory_sha256'],'candidate_executables':p['candidate_executables'],'sdk_archive':pin,'files':{'native-reference-review.json':pin,'component-dispositions.json':pin,'native_toolchain_provenance.json':pin,'toolchain-notices/llvm.txt':pin}}
        self.assertEqual(validate_reference_record(outer,p,'2'*64,'3'*64),outer)
        with self.assertRaises(RendezvousError):validate_reference_record(outer,p,'2'*64,'4'*64)
        with self.assertRaises(RendezvousError):validate_reference_record(dict(outer,files={k:v for k,v in outer['files'].items() if k!='native_toolchain_provenance.json'}),p,'2'*64,'3'*64)
        with self.assertRaises(RendezvousError):validate_reference_record(dict(outer,files=dict(outer['files'],**{'toolchain-notices/runtime.lib':pin})),p,'2'*64,'3'*64)
        for key,value in [('removed_components',['g722','opus']),('graphs',{}),('generated_notice_headings',['webrtc','g722']),('source_commit','3'*40),('sdk_archive',{'size':11,'sha256':'a'*64}),('initial_inventory_sha256','4'*64),('generated_license_sha256','5'*64),('waive_runtime',True)]:
            with self.assertRaises((RendezvousError,KeyError)):validate_reference_delta(dict(delta,**{key:value}),p)
        with self.assertRaises(RendezvousError):validate_reference_record(outer,p,'3'*64,'3'*64)
        with self.assertRaises(RendezvousError):validate_reference_record(dict(outer,files=dict(outer['files'],**{'review.json':pin})),p,'2'*64,'3'*64)
    def test_proof_bytes_never_allow_binary_or_sensitive_content(self):
        for raw in (b'MZfake',b'PK\x03\x04fake',b'\x00',b'-----BEGIN PRIVATE KEY-----',b'github_pat_'+b'a'*24):
            with self.assertRaises((RendezvousError,ValueError)):proof_text(raw,'proofs/evidence.txt')
        with self.assertRaises(RendezvousError):proof_text(b'{"x":1,"x":2}','proofs/evidence.json')
        self.assertEqual(proof_text(b'{"public":"fact"}','proofs/evidence.json'),b'{"public":"fact"}')
    def test_metadata_only_bridge_rejects_paths_and_never_copies_binary(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve();(root/'evidence').mkdir();review=root/'private-review';review.mkdir()
            source={'commit':'1'*40,'tree':'2'*40,'cargo_lock_sha256':'b'*64,'feature_args':builder.FINAL_FEATURE_ARGS,'product_version':'0.2.0'}
            inv={'checkout':source['commit'],'hard_blockers':['private diagnostic C:/secret/path missing source'], 'evidence':{},'executables':{},'review_decisions':[]}
            (review/'candidate-inventory.json').write_text(json.dumps(inv))
            value=make_public_review(root,review/'candidate-inventory.json',source,'123','1')
            path=root/'review-evidence.json';write_json(path,value);self.assertEqual(validate_public_json(path),value)
            self.assertNotIn('secret',path.read_text());self.assertNotIn('C:/',path.read_text())
            self.assertEqual(value['hard_blocker_count'],1);self.assertEqual(value['candidate_executables'],{})
            with self.assertRaises(RendezvousError):relative('../private.txt')
            with self.assertRaises(RendezvousError):relative('C:/private.txt')
            wrong=root/'wrong.json';write_json(wrong,dict(value,extra='MZ'));self.assertRaises(RendezvousError,validate_public_json,wrong)
    def test_new_ref_source_text_then_separately_authorized_encrypted_transfer_read_only_job(self):
        root=Path(__file__).resolve().parents[1]
        workflow=(root/'.github/workflows/native-media-final.yml').read_text(encoding='utf-8')
        self.assertIn('branches: [media-native-rights-final-20261231-r4]',workflow)
        self.assertNotIn('branches: [media-native-rights-final-20261230-r3]',workflow)
        self.assertNotIn('branches: [media-native-final-20261228]',workflow)
        self.assertNotIn('branches: [media-native-rights-final-20261230-r2]',workflow)
        self.assertIn('contents: read',workflow)
        self.assertNotIn('contents: write',workflow)
        self.assertEqual(workflow.count('uses: actions/upload-artifact@'),3)
        self.assertEqual(workflow.count("if-no-files-found: error"),3)
        self.assertIn('/public-review/review-evidence.json',workflow)
        self.assertIn('/rights-review-material/**',workflow)
        self.assertIn('--validate-material',workflow)
        self.assertIn("steps.build.outputs.material_ready == 'true'",workflow)
        self.assertNotIn('member-local-assets/**',workflow)
        self.assertNotIn('custom-sdk/**',workflow)
        self.assertIn("steps.package.outputs.encrypted_assets_ready == 'true'",workflow)
        self.assertIn('native-member-restricted-age-ciphertext',workflow)
        self.assertNotIn('member-local-assets/',workflow)
        with self.assertRaises(RendezvousError):
            proof_text(b'AGE-SECRET-KEY-PQ-1DELIBERATELY-NOT-A-KEY','proofs/transfer.txt')

    def test_independent_proof_allowlist_and_digests(self):
        with tempfile.TemporaryDirectory() as name:
            folder=Path(name).resolve();value={'files':{}}
            for path in CORE_REVIEW_FILES:
                data=b'{"public":true}';(folder/path).parent.mkdir(parents=True,exist_ok=True);(folder/path).write_bytes(data);value['files'][path]={'size':len(data),'sha256':sha_bytes(data)}
            (folder/RECORD).write_bytes(b'{}')
            review_files_local(folder,value)
            (folder/'review.json').write_bytes(b'{"changed":true}')
            with self.assertRaises(RendezvousError):review_files_local(folder,value)
            (folder/'review.json').write_bytes(b'{"public":true}');(folder/'extra.exe').write_bytes(b'MZ')
            with self.assertRaises(RendezvousError):review_files_local(folder,value)
if __name__=='__main__':unittest.main()
