"""Pure fixture tests for strict ordinary stock compiler-source comparison."""
import copy
from pathlib import Path
import tempfile
import unittest
from check_v021_compiled_observation import (require_lineage,compare_trace,
    expected_rows,metadata_ids,exact_targets,OBSERVATION_TREE,PRODUCT_TREE,MAIN_COMMIT,MAIN_TREE,OBS_LOCAL,PRODUCT_LOCAL,OBS_PUBLIC,PRODUCT_PUBLIC)

def fixture():
    # Inert JSON structure only, no PE, private source, receipt or compiler execution.
    model={"packages":[{"name":"registry-demo","version":"1.0.0","features":["clock",""]}],
           "workspace":[{"name":"relayhush-desktop","version":"0.2.1","features":["gpui-shell,stable-client"]},
                        {"name":"relayhush-server","version":"0.2.1","features":["sfu-gateway"]}],
           "patched_packages":[{"name":"patched","version":"1.0.0","features":["x"]}]}
    identities=expected_rows(model)
    by_pid={}
    rows=[]
    for i,(ident,(kind,features)) in enumerate(sorted(identities.items())):
        pid=(f"registry+fixture#{ident}" if kind=="registry" else f"path+fixture#{ident}")
        by_pid[pid]=ident
        for feat in sorted(features):
            target={"name":ident.split('@')[0],"kind":["bin"] if ident.startswith("relayhush-") else ["lib"]}
            rows.append({"reason":"compiler-artifact","package_id":pid,"target":target,
                         "features":list(feat),"fresh":False,"filenames":["inert"],"executable":None})
    rows.append({"reason":"build-finished","success":True})
    return identities,by_pid,rows

class CompiledStockTests(unittest.TestCase):
    def test_workflow_requires_immutable_first_creation(self):
        workflow = (Path(__file__).resolve().parents[1] / '.github/workflows/v021-compiled-stock-observation.yml').read_text()
        guard, = [line.strip() for line in workflow.splitlines() if line.strip().startswith('if:')]
        for predicate in ("github.repository_id == '1511597455'", "github.event.created == true", "github.event.before == '0000000000000000000000000000000000000000'", "github.event.forced == false", "github.event.deleted == false", "github.actor == 'paintdrip'", "github.run_attempt == 1"):
            self.assertIn(predicate, guard.removeprefix('if: ').split(' && '))
        self.assertIn('dtolnay/rust-toolchain@e3de266d830a87de7ef0d2a8fd0427848d6e58f1', workflow)
        self.assertNotIn('dtolnay/rust-toolchain@stable', workflow)
        precheckout=workflow.split('- uses: actions/checkout@',1)[0]
        for marker in ('review/v021-compiled-observation-r3-20270102-8bae82b',
                       'github.event.after == github.sha', "github.run_id != '53242049579'",
                       "github.run_id != '53242628957'", "github.sha != '56d76499191195b26c76a9fbed12244388c67c75'",
                       "github.sha != 'cb2a1e3aed9d4082f1801e7bb239d1f5b4fb3ff9'",
                       '$event.after -cne $env:GITHUB_SHA',"$event.repository.owner.login -cne 'paintdrip'",
                       'ORDINARY_STOCK_SUCCESSOR_FIRST_CREATE_REFUSED'):
            self.assertIn(marker,precheckout)
        self.assertNotIn('review/v021-compiled-observation-20270102-8bae82b',workflow)


    def test_cargo_utf8_is_strict_and_locale_independent(self):
        from check_v021_compiled_observation import read_cargo_text
        with tempfile.TemporaryDirectory() as folder:
            p=Path(folder)/'cargo.json'
            raw='{"description":"Ё ☃"}\n'.encode('utf-8')
            with self.assertRaises(UnicodeDecodeError):raw.decode('cp1252')
            for prefix in (b'',b'\xef\xbb\xbf'):
                p.write_bytes(prefix+raw)
                self.assertEqual(read_cargo_text(p,1000),raw.decode('utf-8'))
            for bad in (b'\xff', b'{}\x00', b'{}\x1f', b'{}\x7f', b'{}\xc2\x85', '{}\u2028'.encode('utf-8')):
                p.write_bytes(bad)
                with self.assertRaises(ValueError):read_cargo_text(p,1000,trace=True)
            p.write_bytes(b'{}')
            with self.assertRaises(ValueError):read_cargo_text(p,1)

    def test_phase_failure_receipt_does_not_disclose_path(self):
        from check_v021_compiled_observation import failure_receipt
        exc=UnicodeDecodeError('utf-8',b'\xff',0,1,'private synthetic path')
        self.assertEqual(failure_receipt('metadata_decode',exc),
                         'V021_ORDINARY_STOCK_COMPILE_BLOCKED phase=metadata_decode UnicodeDecodeError')
        self.assertEqual(failure_receipt('stock_bundle',ValueError('private path /secret')),
                         'V021_ORDINARY_STOCK_COMPILE_BLOCKED phase=stock_bundle ValueError')
        self.assertEqual(failure_receipt('unknown private phase',ValueError('ORDINARY_TEST_FAILURE')),
                         'V021_ORDINARY_STOCK_COMPILE_BLOCKED phase=unknown ORDINARY_TEST_FAILURE')

    def test_exact_lineage_only(self):
        obs=OBS_LOCAL;product=PRODUCT_LOCAL
        require_lineage([obs],obs,OBSERVATION_TREE,[product],product,PRODUCT_TREE,[MAIN_COMMIT],MAIN_TREE)
        require_lineage([OBS_PUBLIC],OBS_PUBLIC,OBSERVATION_TREE,[PRODUCT_PUBLIC],PRODUCT_PUBLIC,PRODUCT_TREE,[MAIN_COMMIT],MAIN_TREE,hosted=True)
        with self.assertRaises(ValueError):require_lineage([obs],obs,OBSERVATION_TREE,[product],product,PRODUCT_TREE,[MAIN_COMMIT],MAIN_TREE,hosted=True)
        with self.assertRaises(ValueError):require_lineage(['1'*40],'1'*40,OBSERVATION_TREE,['2'*40],'2'*40,PRODUCT_TREE,[MAIN_COMMIT],MAIN_TREE)
        for args in (([obs,'3'*40],obs,OBSERVATION_TREE,[product],product,PRODUCT_TREE,[MAIN_COMMIT],MAIN_TREE),
                     ([obs],obs,'4'*40,[product],product,PRODUCT_TREE,[MAIN_COMMIT],MAIN_TREE),
                     ([obs],obs,OBSERVATION_TREE,[product],product,PRODUCT_TREE,['5'*40],MAIN_TREE)):
            with self.assertRaises(ValueError):require_lineage(*args)

    def test_every_artifact_package_and_feature_instance_required(self):
        model,ids,rows=fixture()
        summary=compare_trace(rows,ids,model)
        self.assertEqual(summary['packages'],4)
        self.assertEqual(summary['feature_instances'],5)
        for bad in (rows[1:],rows[:-1],rows+rows[-1:],
                    [dict(rows[0],features=['invented'])]+rows[1:],
                    [dict(rows[0],package_id='unknown')]+rows[1:],
                    [dict(rows[0],fresh=True)]+rows[1:]):
            with self.assertRaises(ValueError):compare_trace(bad,ids,model)

    def test_custom_build_execution_is_not_silently_discarded(self):
        model,ids,rows=fixture()
        row=copy.deepcopy(rows[0]);row['target']={'name':'build-script-build','kind':['custom-build']}
        with self.assertRaises(ValueError):compare_trace([row]+rows,ids,model)
        build={'reason':'build-script-executed','package_id':row['package_id']}
        self.assertEqual(compare_trace([row,build]+rows,ids,model)['build_scripts'],1)
        with self.assertRaises(ValueError):compare_trace([dict(build,package_id='unknown')]+rows,ids,model)

    def test_exact_metadata_source_and_binary_paths(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder).resolve();project=root/'source';target=root/'target'
            pkgs=[];model={'workspace':[], 'packages':[], 'patched_packages':[]}
            trace=[]
            for role,features in (('desktop',['gpui-shell','isolated-media-evidence','portable-provenance','stable-client','voice','voice-vp8-only']),
                                  ('server',['sfu-gateway'])):
                name='relayhush-'+role;pid='path+file:///'+name+'@0.2.1'
                manifest=project/'crates'/role/'Cargo.toml';manifest.parent.mkdir(parents=True)
                manifest.write_text('fixture')
                src=manifest.parent/'main.rs';src.write_text('fixture')
                target_record={'name':name,'kind':['bin'],'crate_types':['bin'],'src_path':str(src)}
                package={'name':name,'version':'0.2.1','source':None,'id':pid,'manifest_path':str(manifest),
                         'features':{f:[] for f in features},'targets':[target_record]}
                model['workspace'].append({'name':name,'version':'0.2.1','features':[','.join(features)]})
                pkgs.append(package)
                exe=target/'x86_64-pc-windows-msvc'/'release'/(name+'.exe')
                exe.parent.mkdir(parents=True,exist_ok=True);exe.write_bytes(b'not a PE fixture')
                trace.append({'reason':'compiler-artifact','target':target_record,'package_id':pid,
                              'features':features,'filenames':[str(exe)],'executable':str(exe)})
            ids,packages=metadata_ids({'packages':pkgs},model,project)
            self.assertEqual(set(exact_targets(trace,ids,packages,target)),{'desktop','server'})
            bad=copy.deepcopy(pkgs);bad[0]['manifest_path']=pkgs[1]['manifest_path']
            with self.assertRaises(ValueError):metadata_ids({'packages':bad},model,project)
            bad=copy.deepcopy(trace);bad[0]['filenames']=[str(project/'crates/desktop/Cargo.toml')]
            with self.assertRaises(ValueError):exact_targets(bad,ids,packages,target)
            bad=copy.deepcopy(trace);bad[0]['features']=['stable-client']
            with self.assertRaises(ValueError):exact_targets(bad,ids,packages,target)
