"""The version-only source preflight must not accept changed registry or old approval bytes."""
from pathlib import Path
import unittest
from check_v021_source_candidate import project_lock,normalize_graph,exact_replacement,PRODUCTS

PACKAGE=b'[[package]]\nname = "relayhush-desktop"\nversion = "0.2.1"\ndependencies = [\n "serde",\n]\n'

class CandidateVersion(unittest.TestCase):
    def test_exact_package_version_projection_is_not_a_global_rewrite(self):
        rows=b''.join(PACKAGE.replace(b'relayhush-desktop',name.encode()) for name in sorted(PRODUCTS))
        registry=b'[[package]]\nname = "registry-fixture"\nversion = "0.2.1"\nsource = "registry+https://github.com/rust-lang/crates.io-index"\n'
        self.assertEqual(project_lock(rows+registry),rows.replace(b'0.2.1',b'0.2.0')+registry)

    def test_lock_rejects_duplicate_wrong_or_external_product_row(self):
        rows=b''.join(PACKAGE.replace(b'relayhush-desktop',name.encode()) for name in sorted(PRODUCTS))
        for bad in (rows+PACKAGE,rows.replace(b'version = "0.2.1"',b'version = "0.2.0"',1),rows.replace(b'dependencies = [',b'source = "registry+https://github.com/rust-lang/crates.io-index"\ndependencies = [',1)):
            with self.assertRaises(ValueError):project_lock(bad)

    def test_graph_maps_only_the_local_first_party_version_and_preserves_feature_rows(self):
        a='relayhush-desktop v0.2.0 (/old/path)|MIT|gpui-shell,stable-client\narboard v3.7.0|MIT OR Apache-2.0|image-data\nfixture v0.2.1|MIT|clock\n'
        b=a.replace('relayhush-desktop v0.2.0 (/old/path)','relayhush-desktop v0.2.1 (/new/path)')
        self.assertEqual(normalize_graph(a,'0.2.0'),normalize_graph(b,'0.2.1'))
        self.assertNotEqual(normalize_graph(a,'0.2.0'),normalize_graph(b.replace('image-data','image-data,other'),'0.2.1'))
        for bad in (b.replace('(/new/path)',''),b.replace('relayhush-desktop v0.2.1','relayhush-desktop v0.2.0')):
            with self.assertRaises(ValueError):normalize_graph(bad,'0.2.1')

    def test_nonversion_delta_must_not_be_rebound(self):
        exact_replacement(b'version=old\nlicense=MIT',b'version=new\nlicense=MIT',b'version=old',b'version=new')
        with self.assertRaises(ValueError):exact_replacement(b'version=old\nlicense=MIT',b'version=new\nlicense=other',b'version=old',b'version=new')

    def test_only_the_two_explicit_commit_ids_with_the_same_exact_tree_are_admitted(self):
        from check_v021_source_candidate import require_base_identity,BASE_COMMIT,BASE_TREE
        require_base_identity(BASE_COMMIT,BASE_TREE)
        for bad in ((BASE_COMMIT,'0'*40),(BASE_COMMIT,'1'*40),('2'*40,BASE_TREE)):
            with self.assertRaises(ValueError):require_base_identity(*bad)

    def test_candidate_requires_sole_accepted_direct_parent(self):
        from check_v021_source_candidate import require_direct_parent,BASE_COMMIT,BASE_TREE
        require_direct_parent([BASE_COMMIT], BASE_TREE)
        for parents,tree in ((['2'*40],BASE_TREE),([BASE_COMMIT,BASE_COMMIT],BASE_TREE),
                             ([BASE_COMMIT],'0'*40),([],BASE_TREE)):
            with self.assertRaises(ValueError):require_direct_parent(parents,tree)

    def test_metadata_normalizes_only_expected_local_id_and_version(self):
        from check_v021_source_candidate import normalize_metadata
        import tempfile
        with tempfile.TemporaryDirectory() as old, tempfile.TemporaryDirectory() as new:
            def fixture(root, version):
                # Cargo emits canonical checkout paths. Resolve the fixture's
                # existing temporary root once before constructing any IDs or
                # metadata paths; the real validator remains exact.
                root=Path(root).resolve(strict=True)
                paths={name:root/'crates'/name.removeprefix('relayhush-') for name in PRODUCTS}
                paths['from_variants']=root/'crates'/'relayhush-enum-compat'
                packages=[]
                for name,path in sorted(paths.items()):
                    ver='1.0.2' if name=='from_variants' else version
                    id=path.as_uri().replace('file:','path+file:')+'#'+name+'@'+ver
                    packages.append({'name':name,'version':ver,'id':id,'source':None,
                                     'license':'MIT','manifest_path':str(path/'Cargo.toml'),
                                     'dependencies':[],'features':{},'targets':[]})
                reg={'name':'demo','version':'0.2.1','id':'registry+https://github.com/rust-lang/crates.io-index#demo@0.2.1',
                     'source':'registry+https://github.com/rust-lang/crates.io-index','license':'MIT',
                     'manifest_path':str(root/'registry/demo-0.2.1/Cargo.toml'),
                     'dependencies':[],'features':{'clock':[]},'targets':[]}
                members=[p['id'] for p in packages]
                packages.append(reg)
                return {'packages':packages,'workspace_members':members,'workspace_default_members':members,
                        'resolve':{'root':None,'nodes':[{'id':p['id'],'deps':[],'dependencies':[],'features':[]} for p in packages]},
                        'workspace_root':str(root),'target_directory':str(root/'target'),
                        'build_directory':str(root/'target'),'version':1,'metadata':None}
            # Synthetic equivalent root with '..' (portable on Windows and
            # Unix, no symlink privilege or actual device access). The
            # fixture must model Cargo's canonical workspace path, not its
            # caller's lexical alias.
            (Path(old)/'fixture_alias').mkdir()
            alias=Path(old)/'fixture_alias'/'..'
            self.assertEqual(alias.resolve(),Path(old).resolve())
            self.assertEqual(normalize_metadata(fixture(alias,'0.2.0'),alias,'0.2.0'),
                             normalize_metadata(fixture(old,'0.2.0'),Path(old),'0.2.0'))
            a=fixture(old,'0.2.0'); b=fixture(new,'0.2.1')
            # Never accept a raw alternate manifest in incoming metadata,
            # even if it resolves to the same lexical fixture location.
            bad_alias=fixture(old,'0.2.0')
            local=next(p for p in bad_alias['packages'] if p['name']=='from_variants')
            local['manifest_path']=str(alias/'crates'/'relayhush-enum-compat'/'Cargo.toml')
            with self.assertRaisesRegex(ValueError,'unexpected local package version or manifest path'):
                normalize_metadata(bad_alias,alias,'0.2.0')
            # Fixed booleans for owned synthetic temp roots only, no paths.
            print('V021_METADATA_FIXTURE_TEMP_ROOT_ALIAS old='+str(Path(old)!=Path(old).resolve(strict=True)).lower()+
                  ' new='+str(Path(new)!=Path(new).resolve(strict=True)).lower())
            self.assertEqual(normalize_metadata(a,Path(old),'0.2.0'),normalize_metadata(b,Path(new),'0.2.1'))
            b['packages'][-1]['features']['extra']=[]
            self.assertNotEqual(normalize_metadata(a,Path(old),'0.2.0'),normalize_metadata(b,Path(new),'0.2.1'))
            b['packages'][-1]['source']=None
            with self.assertRaises(ValueError):normalize_metadata(b,Path(new),'0.2.1')
