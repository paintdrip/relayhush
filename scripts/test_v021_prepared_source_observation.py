"""Synthetic unit fixtures only; never manufacture a native acceptance record."""
import copy
import json
import tempfile
from pathlib import Path
import unittest
from rehearse_v021_prepared_source import (load_model,compare_actual,source_identity,require_source_lineage,project_stage_proofs,sha,BASE_COMMIT,BASE_TREE,SOURCE_LOCAL,TREE)

ROOT=Path(__file__).resolve().parents[1]
class Observation(unittest.TestCase):
    def test_exact_independently_generated_model_file_and_explicit_scope(self):
        model=load_model(ROOT/'tools/native-notices/evidence/v021-prepared-source-model-NONAUTHORIZING.json')
        self.assertEqual(len(model['packages']),433)
        self.assertEqual(len(model['patched_packages']),3)
        self.assertEqual(len(model['blockers']),2)
        self.assertEqual(model['host'],'x86_64-unknown-linux-gnu')
        with tempfile.TemporaryDirectory() as folder:
            bad=Path(folder)/'altered.json'
            raw=(ROOT/'tools/native-notices/evidence/v021-prepared-source-model-NONAUTHORIZING.json').read_bytes()
            bad.write_bytes(raw.replace(b'Win32_Devices_FunctionDiscovery',b'Win32_Devices_FAKE',1))
            with self.assertRaises(ValueError):load_model(bad)
    def test_wrong_source_identity_or_tree_is_never_an_observation(self):
        with self.assertRaises(ValueError):source_identity(ROOT)
    def test_real_host_compare_cannot_ignore_focal_features_or_source_notices(self):
        model=load_model(ROOT/'tools/native-notices/evidence/v021-prepared-source-model-NONAUTHORIZING.json')
        # In-memory negative-control shape only; not an actual Windows observation.
        synthetic=copy.deepcopy(model);synthetic['host']='x86_64-pc-windows-msvc';synthetic['blockers']=[]
        self.assertEqual(compare_actual(synthetic,model),[])
        for mutate in (lambda d:d.update(host='x86_64-unknown-linux-gnu'),lambda d:d.update(blockers=model['blockers']),lambda d:next(r for r in d['packages'] if r['name']=='windows' and r['version']=='0.62.2').update(features=['unreviewed']),lambda d:d['patched_packages'][0].update(checksum='0'*64)):
            bad=copy.deepcopy(synthetic);mutate(bad)
            with self.assertRaises(ValueError):compare_actual(bad,model)

    def test_exact_parent_product_tree_and_public_scope(self):
        require_source_lineage([SOURCE_LOCAL],SOURCE_LOCAL,TREE,[BASE_COMMIT],BASE_TREE,hosted=False)
        public='1'*40
        require_source_lineage([public],public,TREE,[BASE_COMMIT],BASE_TREE,hosted=True)
        for args in (
          ([public],public,TREE,['2'*40],BASE_TREE),
          ([public],public,'3'*40,[BASE_COMMIT],BASE_TREE),
          ([public,'4'*40],public,TREE,[BASE_COMMIT],BASE_TREE),
          ([public],public,TREE,[BASE_COMMIT],'5'*40),
          (['6'*40],public,TREE,[BASE_COMMIT],BASE_TREE),
        ):
            with self.assertRaises(ValueError):require_source_lineage(*args,hosted=True)

    def test_stage_proof_projection_changes_only_commit_and_bound_digest(self):
        def raw(d):return (json.dumps(d,indent=2,sort_keys=True)+'\n').encode()
        def pair(commit):
            media=raw({'source_commit':commit,'source_content':'exact'})
            render=raw({'source_commit':commit,'base_stage_proof_sha256':sha(media),'other':'exact'})
            return media,render
        media,render=pair(SOURCE_LOCAL);public='7'*40
        self.assertEqual(project_stage_proofs(*pair(public),public),(sha(media),sha(render)))
        self.assertEqual(project_stage_proofs(media,render,SOURCE_LOCAL),(sha(media),sha(render)))
        public_media,public_render=pair(public)
        with self.assertRaises(ValueError):project_stage_proofs(public_media,public_render.replace(sha(public_media).encode(),b'0'*64),public)
        changed=public_media.replace(b'exact',b'other')
        changed_render=public_render.replace(sha(public_media).encode(),sha(changed).encode())
        self.assertNotEqual(project_stage_proofs(changed,changed_render,public),(sha(media),sha(render)))
